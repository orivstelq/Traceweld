import json
import subprocess
import sys
from copy import deepcopy
from hashlib import sha256

import pytest
from traceweld.evaluation.fixtures import MANIFEST, ordinary
from traceweld.offline.core import dump, import_data, load, replay
from traceweld.offline.examples import example, instrument
from traceweld.offline.io import DEPTH, INPUT, OUTPUT, bounded, parse, publish, read
from traceweld.offline.otlp import ATTRIBUTES, PER_RECORD, SPANS

from traceweld.research.contracts import digest, encode
from traceweld.workbench.simulator import simulate

CANARY = "private-canary-91852"


def doc():
    return ordinary(MANIFEST["traces"][0])


def spans(d):
    return d["resourceSpans"][0]["scopeSpans"][0]["spans"]


def bundle(d):
    return import_data(encode(d))


@pytest.mark.parametrize(
    "field,bad",
    [
        ("traceId", "0" * 32),
        ("traceId", "a" * 31),
        ("spanId", "0" * 16),
        ("spanId", "x" * 16),
        ("parentSpanId", "0" * 16),
        ("parentSpanId", None),
        ("links", [{}]),
        ("links", [{"traceId": "1" * 32, "spanId": "0" * 16}]),
        ("kind", 6),
        ("kind", "SERVER"),
        ("kind", True),
        ("status", {"code": 3}),
        ("status", {"code": "1"}),
        ("startTimeUnixNano", 1.5),
        ("startTimeUnixNano", "1e5"),
        ("endTimeUnixNano", 1),
        ("endTimeUnixNano", 2**64),
        ("attributes", {}),
        ("attributes", [{"key": "a", "value": {"intValue": 2**63}}]),
        ("attributes", [{"key": "a", "value": {"boolValue": 1}}]),
        ("name", ""),
        ("events", [{}]),
        ("attributes", [{"key": "a", "value": {"boolValue": True, "stringValue": "x"}}]),
        ("attributes", [{"key": "a", "value": {"stringValue": "a"}}] * 2),
    ],
)
def test_invalid_span(field, bad):
    d = doc()
    spans(d)[0][field] = bad
    with pytest.raises(ValueError):
        bundle(d)


@pytest.mark.parametrize(
    "invalid",
    [
        {},
        {"resourceSpans": []},
        {"resourceSpans": [{}]},
        {"resourceSpans": [{"scopeSpans": [{"spans": []}]}]},
        {"resourceSpans": [{"scopeSpans": {}}]},
    ],
)
def test_invalid_container(invalid):
    with pytest.raises(ValueError):
        bundle(invalid)


def test_integers_and_order():
    d = doc()
    s = spans(d)[0]
    s.update(
        traceId="A" * 32,
        spanId="B" * 16,
        startTimeUnixNano=2**64 - 11,
        endTimeUnixNano=str(2**64 - 1),
        events=[{"timeUnixNano": str(2**64 - 5), "name": CANARY}, {"timeUnixNano": 1, "name": "early"}],
        links=[{"traceId": "1" * 32, "spanId": spans(d)[1]["spanId"]}],
    )
    expected = bundle(d)
    assert "event_outside_span" in expected.quality and "missing_parent" in expected.quality
    assert sorted(int(v.duration_ns) for v in expected.timing.waterfall) == [5, 5, 10]
    s.update(traceId="a" * 32, spanId="b" * 16, unknown=CANARY, startTimeUnixNano=str(2**64 - 11))
    s["events"].reverse()
    spans(d).reverse()
    got = bundle(d)
    assert (
        got.source != expected.source
        and got.content_sha256 == expected.content_sha256
        and got.timing == expected.timing
    )
    assert got.report is None and got.mode is None
    with pytest.raises(ValueError):
        replay(got.source, got.facts, "learned")


def test_parent_links_and_identity():
    d = doc()
    a, b, c = spans(d)
    base = bundle(d)
    root = next(t for t in base.timing.waterfall if t.offset_ns == "0")
    assert root.child_union_ns == "7"
    a["parentSpanId"] = c["spanId"]
    b["links"] = [{"spanId": "a" * 16, "traceId": "b" * 32}]
    b["droppedLinksCount"] = 2
    b["droppedEventsCount"] = 1
    assert {
        "parent_cycle",
        "possible_clock_skew_or_async",
        "external_link",
        "dropped_links",
        "dropped_events",
    } <= set(bundle(d).quality)
    spans(d).append(dict(a, traceId="2" * 32))
    assert len(bundle(d).facts.spans) == 4
    spans(d).append(a)
    assert "duplicate_span" in bundle(d).quality
    spans(d).append(dict(a, kind=1))
    with pytest.raises(ValueError, match="conflicting duplicate"):
        bundle(d)


def test_budgets(tmp_path):
    raw = b'{"x":1}'
    assert parse(raw.ljust(INPUT)) == {"x": 1}
    nested = lambda n: b'{"x":' + b"[" * n + b"]" * n + b"}"
    parse(nested(DEPTH - 1))
    for bad in (
        raw.ljust(INPUT + 1),
        nested(DEPTH),
        b'{"x":1,"x":2}',
        b'{"x":NaN}',
        b'{"x":1e999}',
        b"\xff",
    ):
        with pytest.raises(ValueError):
            parse(bad)
    path = tmp_path / "x"
    publish(path, b"a" * OUTPUT)
    assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(ValueError):
        read(path)
    with pytest.raises(FileExistsError):
        publish(path, raw)
    assert read(path, OUTPUT) == b"a" * OUTPUT
    with pytest.raises(ValueError):
        publish(tmp_path / "large", b"a" * (OUTPUT + 1))
    with pytest.raises(ValueError):
        bounded("x" * OUTPUT)


def test_record_and_attribute_limits():
    d = doc()
    a = spans(d)[0]
    spans(d)[:] = [dict(a, spanId=f"{i + 1:016x}") for i in range(SPANS)]
    assert len(bundle(d).facts.spans) == SPANS
    spans(d).append(a)
    with pytest.raises(ValueError):
        bundle(d)
    attrs = [{"key": str(i), "value": {"intValue": "4"}} for i in range(PER_RECORD)]
    spans(d)[:] = [dict(a, attributes=attrs)] * (ATTRIBUTES // PER_RECORD)
    bundle(d)
    spans(d).append(dict(a, attributes=attrs[:1]))
    with pytest.raises(ValueError, match="attribute budget"):
        bundle(d)
    spans(d)[:] = [dict(a, attributes=attrs * 2)]
    with pytest.raises(ValueError):
        bundle(d)
    link = {"traceId": "1" * 32, "spanId": "2" * 16}
    spans(d)[:] = [dict(a, links=[link] * 64)] * 33
    with pytest.raises(ValueError, match="link/event budget"):
        bundle(d)


def test_replay_and_tamper():
    for kind in ("incomplete", "native", "bridge"):
        raw, side = example(kind)
        b = import_data(raw, "native" if kind == "native" else "otlp", side)
        assert load(dump(b)) == b and dump(load(dump(b))) == dump(b)
        envelope = parse(dump(b))
        envelope["bundle"]["quality"] = ["invented"]
        with pytest.raises(ValueError):
            load(encode(envelope))
        envelope["checksum"] = digest(envelope["bundle"])
        with pytest.raises(ValueError):
            load(encode(envelope))
    assert b.report.accepted and b.report.accepted[0].mechanism == "holder"
    assert b.content_sha256 == import_data(example("native")[0], "native").content_sha256


@pytest.mark.parametrize(
    "field",
    [
        "clock",
        "unit",
        "cutoff_ms",
        "export_sha256",
        "bindings",
        "receipt",
        "time",
        "name",
        "status",
        "parent",
        "duplicate",
        "lost",
        "producer",
    ],
)
def test_bridge_mismatch(field):
    raw, side = example("bridge")
    d = parse(raw)
    b = parse(side)
    if field in ("clock", "unit", "cutoff_ms", "export_sha256"):
        b[field] = 0
    elif field == "bindings":
        b["bindings"][0] = b["bindings"][1]
    elif field == "receipt":
        b["capture"]["receipts"].popitem()
    elif field in ("lost", "producer"):
        next(iter(b["capture"]["receipts"].values()))[field] = 99
    else:
        s = spans(d)[0]
        if field == "time":
            s["startTimeUnixNano"] = "1"
        if field == "status":
            s["status"]["code"] = 0
        if field == "name":
            s["name"] = "checkout"
        if field == "parent":
            s["parentSpanId"] = "a" * 16
        if field == "duplicate":
            spans(d).append(s)
        raw = encode(d)
        b["export_sha256"] = sha256(raw).hexdigest()
    with pytest.raises(ValueError):
        import_data(raw, sidecar=encode(b))


def test_native_strict():
    c = simulate(21, "query")
    d = c.model_dump(mode="json")
    b = import_data(encode(d), "native")
    d["window"]["records"].reverse()
    assert import_data(encode(d), "native").content_sha256 == b.content_sha256
    for row in ("missing", "conflict", "gap", "consumer", "orphan"):
        with pytest.raises(ValueError):
            import_data(encode(simulate(21, row)), "native")
    for field in ("ends", "source", "receipts"):
        bad = deepcopy(d)
        del bad[field]
        with pytest.raises(ValueError):
            import_data(encode(bad), "native")
    d["window"]["records"] *= 4
    with pytest.raises(ValueError):
        import_data(encode(d), "native")


def test_canary_and_cli(tmp_path):
    d = doc()
    r = d["resourceSpans"][0]
    r["resource"] = {"attributes": [{"key": "service.name", "value": {"stringValue": CANARY}}]}
    s = spans(d)[0]
    s.update(
        name=CANARY,
        status={"code": 2, "message": CANARY},
        attributes=[{"key": CANARY, "value": {"stringValue": CANARY}}],
    )
    path = tmp_path / CANARY
    path.write_bytes(encode(d))
    out = tmp_path / "result"

    def run(*args, ok=True):
        result = subprocess.run(
            [sys.executable, "-m", "traceweld.offline", *args], capture_output=True, check=False
        )
        assert (result.returncode == 0) == ok
        assert CANARY.encode() not in result.stdout + result.stderr
        return result.stdout

    run("import", path, "--out", out)
    assert CANARY.encode() not in out.read_bytes() and s["traceId"].encode() not in out.read_bytes()
    assert run("inspect", out) == run("replay", out) == out.read_bytes() + b"\n"
    run("import", path, "--out", out, ok=False)
    s["spanId"] = CANARY
    path.write_bytes(encode(d))
    run("import", path, "--out", tmp_path / "bad", ok=False)
    run("import", path, "--format", CANARY, ok=False)
    native = json.loads(example("native")[0])
    for row in native["window"]["records"]:
        row["operation"] = CANARY
    safe = dump(import_data(encode(native), "native"))
    assert CANARY.encode() not in safe and row["ref"].encode() not in safe


def test_measured_example():
    b = import_data(instrument(), origin="instrumented-demo")
    assert b.source.origin == "instrumented-demo" and len(b.timing.dependencies) == 1
    assert {o.operation for o in b.timing.operations} == {"catalog", "checkout"}
    assert all(int(o.min_ns) >= 25_000_000 for o in b.timing.operations)


def test_duplicate_normalization():
    d = doc()
    first = spans(d)[0]
    first["attributes"] = [{"key": "n", "value": {"intValue": "3"}}]
    first["events"] = [{"name": "x", "timeUnixNano": "12"}]
    clone = deepcopy(first)
    clone["events"][0].update(timeUnixNano=12, futureField="ignored")
    clone["attributes"][0]["value"]["intValue"] = 3
    spans(d).append(clone)
    assert "duplicate_span" in bundle(d).quality
    clone["droppedAttributesCount"] = 1
    with pytest.raises(ValueError, match="conflicting duplicate"):
        bundle(d)


def test_reject_partial_native_before_verify(monkeypatch):
    def unexpected(*args):
        pytest.fail("incomplete import reached verifier")

    monkeypatch.setattr("traceweld.offline.core.verify", unexpected)
    for row in ("gap", "conflict", "detached", "missing"):
        with pytest.raises(ValueError):
            import_data(encode(simulate(21, row)), "native")
    raw = parse(example("native")[0])
    raw["window"]["records"][0]["log"] = "failed"
    with pytest.raises(ValueError):
        import_data(encode(raw), "native")
