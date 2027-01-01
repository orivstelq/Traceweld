"""Predictions use only the specified interventions and receipt rules."""

import json
from contextlib import asynccontextmanager
from copy import deepcopy
from hashlib import sha256

import pytest
from challenge import build
from fastapi import FastAPI
from fastapi.testclient import TestClient
from traceweld.evaluation.fixtures import schedule
from traceweld.offline.core import dump, import_data, load, replay
from traceweld.offline.examples import example, resource
from traceweld.offline.io import INPUT, OUTPUT, bounded, parse, publish

from traceweld.research.contracts import digest, encode, opaque
from traceweld.workbench.api import FIT, render, router
from traceweld.workbench.contracts import Capture, Hypothesis
from traceweld.workbench.measure import measure, segment
from traceweld.workbench.ranking import order
from traceweld.workbench.verify import analyze, rank, verify


def capture(d):
    return Capture.model_validate_json(encode(d))


def test_client_lifecycle():
    events = []

    @asynccontextmanager
    async def lifecycle(app):
        events.append("startup")
        yield
        events.append("shutdown")

    app = FastAPI(lifespan=lifecycle)
    app.include_router(router)
    with TestClient(app) as client:
        assert events == ["startup"]
        assert client.get("/api/engineering/replay/2").content == render(2, "deterministic")
    assert events == ["startup", "shutdown"]


@pytest.mark.parametrize("last,expected", [("..jj.", set()), ("..jj..", {"query", "journal"})])
def test_global_recovery(last, expected):
    c = capture(build(["qq...", last, ".....", "....."]))
    r = analyze(c)
    assert {p.mechanism for p in r.accepted} == expected
    if not expected:
        assert "EPISODE_BOUNDARY_UNCERTAIN" in r.abstention.codes


@pytest.mark.parametrize("change", [-1, 0, 1])
def test_witness_elapsed(change):
    d = build(["qq.."])
    for s in d["window"]["records"]:
        if s["at"] < 4900 or s["ms"] < 150:
            continue
        s["ms"] -= 51 - change
        rc = d["receipts"][s["ref"]]
        if rc["slot"] == "ingress":
            s["wait"] -= 51 - change
            rc["wait"]["end"] -= 51 - change
        else:
            rc["flush"]["start"] = rc["query"]["start"]
            rc["flush"]["end"] = rc["flush"]["start"] + 6
            rc["query"]["end"] -= 49
            s["metrics"]["query"] -= 49
    for rc in d["receipts"].values():
        if rc["slot"] == "task":
            rc["join"] = "all"
            rc["flush"] = {"start": 3, "end": 9}
    r = analyze(capture(d))
    assert all(
        f.excess["query"] == 152 and f.elapsed_ms - f.normal_ms == 150 + change
        for f in r.features
        if f.symptom
    )
    assert bool(r.accepted) == (change >= 0)


@pytest.mark.parametrize("amt", [99, 100, 101])
def test_rank_exact(amt):
    c = schedule([[(amt, 45)] * 2])
    a = measure(c)
    segment(a, c)
    assert len(a.episodes) == 1
    assert bool(rank(a)) == (amt >= 100)
    assert not analyze(c).accepted


def test_ties_caps_and_scope():
    c = capture(build(["qq..jj.."]))
    a = measure(c)
    segment(a, c)
    pool = rank(a)
    assert len(pool) == 2
    for bias in (-0.001, 0, 0.001):
        filtered, sorted_pool, values = order(a, pool, (bias, 0, 0, 0, 0, 0, 0))
        assert sorted_pool == pool and values[0] == values[1]
        assert filtered == (pool if bias >= 0 else ())
        if not bias:
            assert values == [0.5] * 2
    for n in [95, 96, 97]:
        with pytest.raises(ValueError, match="^Excessive" if n > 96 else "^Duplicate"):
            verify(c, (pool[0],) * n)
        data = {
            "episode": pool[0].episode,
            "mechanism": "query",
            "refs": tuple(opaque(i) for i in range(n)),
        }
        if n > 96:
            with pytest.raises(ValueError):
                Hypothesis(**data)
        else:
            assert len(Hypothesis(**data).refs) == n
    with pytest.raises(ValueError):
        verify(c, (pool[0], pool[0]))
    for bad in [(opaque("missing"),), pool[1].refs, pool[0].refs[:1] * 2]:
        with pytest.raises(ValueError):
            verify(c, (pool[0].model_copy(update={"refs": bad}),))
    assert not verify(c, pool[:1]).accepted
    assert len(verify(c, pool[::-1]).accepted) == 2


def test_invariants():
    d = build(["qq..qq..."])

    def view(doc):
        r = analyze(capture(doc))
        return [(a.operation, a.mechanism, len(a.evidence.witnesses)) for a in r.accepted]

    expected = view(d)
    assert len(expected) == 2
    shifted = deepcopy(d)["window"]
    for k in ["start", "onset", "cutoff"]:
        shifted[k] += 5432
    for row in shifted["records"]:
        for k in ["at", "seen", "received"]:
            row[k] += 5432
    assert view(dict(d, window=shifted)) == expected
    data = encode(d)
    for r in d["window"]["records"]:
        for k in ("trace", "ref"):
            data = data.replace(r[k].encode(), opaque("relabel", r[k]).encode())
    assert view(parse(data)) == expected
    d["window"]["records"].reverse()
    assert view(d) == expected
    d["window"]["records"].reverse()
    for _ in range(2):
        r = d["window"]["records"].pop()
        with pytest.raises(ValueError):
            capture(d)
        d["receipts"].pop(r["ref"])
        d["ends"][r["service"]] -= 1
    assert view(d) == expected


@pytest.mark.parametrize(
    "fault",
    ["owner", "lease", "blocking", "loss", "stream", "retry", "join", "lost", "async_work", "clock"],
)
def test_native_near_miss(fault):
    d = json.loads(example("native")[0]) if fault in ("owner", "lease") else build(["rr..."])
    assert import_data(encode(d), "native").report.accepted
    receipts = d["receipts"]
    row = next(
        x
        for x in receipts.values()
        if x["slot"] == "task" and (x.get("holder") or fault not in ("owner", "lease"))
    )
    if fault == "owner":
        row["holder"] = opaque("other")
    if fault == "lease":
        receipts[row["holder"]]["lease"]["end"] -= 1
    if fault == "blocking":
        next(x for x in receipts.values() if x["slot"] == "ingress")["waits_for"] = opaque("other")
    if fault == "stream":
        d["ends"].popitem()
    if fault == "loss":
        row["lost"] = 1
    if fault == "retry":
        next(x for x in receipts.values() if len(x.get("attempts", ())) == 2)["attempts"].reverse()
    if fault in ("join", "lost"):
        row.pop(fault)
    if fault == "async_work":
        d["window"]["records"][0].pop(fault)
    raw = encode(d)
    if fault == "clock":
        raw = raw.replace(b'"onset":4900', b'"onset":4900.0000000000000001')
    with pytest.raises(ValueError):
        import_data(raw, "native")


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_native_budgets(delta):
    d = build(["." * 20] * 2)
    assert len(d["window"]["records"]) == 96
    if delta < 0:
        d = build(["." * 19, "." * 20])
    if delta:
        ref = opaque("background")
        d["window"]["records"].append(
            {
                "ref": ref,
                "service": "batch",
                "operation": "compact",
                "trace": opaque("batch"),
                "at": 28000,
                "ms": 10,
                "seen": 28010,
                "received": 28011,
                "async_work": True,
                "error": False,
            }
        )
        d["ends"]["batch"] = 1
        d["receipts"][ref] = {
            "producer": 1,
            "consumer": 1,
            "lost": 0,
            "cpu_pct": 4,
            "slot": "scheduled",
            "resource": opaque("unrelated"),
            "lease": {"start": 0, "end": 10},
        }
    assert len(d["window"]["records"]) == len(d["receipts"]) == 96 + delta

    def check(d):
        if delta > 0:
            with pytest.raises(ValueError):
                import_data(encode(d), "native")
        else:
            assert import_data(encode(d), "native").disposition == "no-material-symptom"

    check(d)
    check(build([".."] * (5 + delta)))
    d = build(["rr..."])
    if delta > 0:
        a = next(x["attempts"] for x in d["receipts"].values() if len(x.get("attempts", [])) == 2)
        a.append(a[-1])
        with pytest.raises(ValueError):
            capture(d)
    else:
        assert capture(build(["rr..." if delta == 0 else "qq..."]))


def span(i):
    return {
        "name": "catalog",
        "spanId": f"{i + 1:016x}",
        "traceId": "a" * 32,
        "startTimeUnixNano": 10**18 + i + 1,
        "endTimeUnixNano": str(10**18 + i + 2),
    }


def raw(rows):
    return encode({"resourceSpans": [resource("demo-shop", rows)]})


@pytest.mark.parametrize("delta", [-1, 0, 1])
@pytest.mark.parametrize(
    "budget",
    [
        "input",
        "output",
        "bundle",
        "depth",
        "string",
        "spans",
        "resources",
        "scopes",
        "attrs",
        "all_attrs",
        "events",
        "links",
        "aux",
        "nano",
    ],
)
def test_edges(budget, delta, tmp_path):
    d = span(0)
    data = raw([d])

    def attempt():
        if budget == "input":
            return import_data(data.ljust(INPUT + delta))
        if budget == "bundle":
            return load(dump(import_data(data)).ljust(OUTPUT + delta))
        if budget == "depth":
            return parse(b'{"x":' + b"[" * (23 + delta) + b"]" * (23 + delta) + b"}")
        if budget == "output":
            dest = tmp_path / "out"
            try:
                publish(dest, bounded("x" * (OUTPUT - 2 + delta)))
            finally:
                assert dest.exists() == (delta <= 0)
            return True
        if budget == "string":
            d["name"] = "a" * (4096 + delta)
        if budget == "nano":
            d["endTimeUnixNano"] = str(2**64 - 1 + delta)
        if budget == "spans":
            return import_data(raw([span(i) for i in range(1024 + delta)]))
        if budget == "resources":
            return import_data(
                encode(
                    {
                        "resourceSpans": [{"scopeSpans": []} for _ in range(1023 + delta)]
                        + [resource("demo-shop", [d])]
                    }
                )
            )
        if budget == "scopes":
            return import_data(
                encode(
                    {
                        "resourceSpans": [
                            {"scopeSpans": [{"spans": []}] * (1023 + delta) + [{"spans": [d]}]}
                        ]
                    }
                )
            )
        if budget in ("attrs", "all_attrs", "events", "links", "aux"):
            field = {"attrs": "attributes", "all_attrs": "attributes", "aux": "events"}.get(
                budget, budget
            )
            total = {"aux": 2048, "all_attrs": 4095}.get(budget, 64) + delta
            rows = []
            while total:
                n = min(total, 64) if budget in ("aux", "all_attrs") else total
                a = span(len(rows))
                a[field] = [
                    {"key": str(i), "value": {"intValue": "1"}}
                    if field == "attributes"
                    else {"traceId": "b" * 32, "spanId": "c" * 16}
                    if field == "links"
                    else {"name": "event", "timeUnixNano": 10**18 + 1}
                    for i in range(n)
                ]
                rows.append(a)
                total -= n
            return import_data(raw(rows))
        return import_data(raw([d]))

    if delta > 0:
        with pytest.raises(ValueError):
            attempt()
    else:
        assert attempt()


def test_trace_contract():
    a = span(0)
    b = dict(span(1), traceId="A" * 32, parentSpanId=a["spanId"], unknown=5)
    b.update(
        status={"code": 2, "message": "SECRET-TW"},
        attributes=[{"key": "SECRET-TW", "value": {"stringValue": "SECRET-TW"}}],
    )
    value = import_data(raw([b, a]))
    assert value.report is None and b"SECRET-TW" not in dump(value)
    assert value.timing.waterfall[1].offset_ns == "1" and "possible_clock_skew_or_async" in value.quality
    for mode in ("combined", "learned"):
        with pytest.raises(ValueError):
            replay(value.source, value.facts, mode)
    for payload in [
        raw([a]) * 2,
        raw([a]) + b"\n" + raw([a]),
        b"\x1f\x8b",
        b"\x0a\x01",
        b'{"spans":[]}',
        b'{"resource_spans":[]}',
        raw([dict(a, attributes=[{"key": "n", "value": {"arrayValue": {"values": []}}}])]),
        raw([dict(a, kind="INTERNAL")]),
    ]:
        with pytest.raises(ValueError):
            import_data(payload)
    assert len(import_data(raw([a, dict(a, traceId="b" * 32)])).facts.spans) == 2
    envelope = parse(dump(value))
    envelope["bundle"]["timing"]["waterfall"][0]["duration_ns"] = "5"
    envelope["checksum"] = digest(envelope["bundle"])
    with pytest.raises(ValueError):
        load(encode(envelope))


def test_bridge_ambiguity():
    raw_data, side = example("bridge")
    b = parse(side)
    for k, v in (("version", "checkout-bridge-2"), ("bindings", b["bindings"][1:])):
        with pytest.raises(ValueError):
            import_data(raw_data, sidecar=encode(dict(b, **{k: v})))
    a, binding = b["bindings"][:2]
    a["spanId"] = binding["spanId"].upper()
    a["traceId"] = binding["traceId"].upper()
    with pytest.raises(ValueError):
        import_data(raw_data, sidecar=encode(b))
    assert sha256(raw_data).hexdigest() == b["export_sha256"]


def test_rank_cannot_override():
    c = capture(build(["qq...."], "loss"))
    a = measure(c)
    segment(a, c)
    for weights in (FIT, (100, 0, 0, 0, 0, 0, 0)):
        for proposals in order(a, rank(a), weights)[:2]:
            r = verify(c, proposals)
            assert not r.accepted and "INCOMPLETE_STREAM_CONTINUITY" in r.abstention.codes


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_metric_budget(delta):
    from typing import get_args

    from traceweld.robustness.schema import FieldName

    d = build(["qq..."])
    names = get_args(FieldName.__value__)
    assert len(names) >= 25
    row = d["window"]["records"][0]
    row["metrics"] = {k: 1 for k in names[: 24 + delta]}
    if delta == 1:
        with pytest.raises(ValueError):
            capture(d)
    else:
        assert import_data(encode(d), "native").report.accepted


def test_mask_join_and_precision():
    from traceweld.offline.native import native

    d = build(["qq..."])
    for row in d["window"]["records"]:
        row["operation"] = "private-test-op"
    c = native(d)
    data = encode(c)
    assert b"private-test-op" not in data
    assert len({r.operation for r in c.window.records}) == 1
    assert set(c.receipts).isdisjoint(d["receipts"])
    assert all(c.receipts[s.parent].waits_for == s.ref for s in c.window.records if s.parent)
    assert analyze(c).accepted
    raw, side = example("bridge")
    b = parse(side)
    b["capture"]["window"]["records"][0].pop("async_work")
    with pytest.raises(ValueError):
        import_data(raw, sidecar=encode(b))


def test_reject_duplicate_receipt():
    d = build(["qq..."])
    key = next(iter(d["receipts"]))
    raw = encode(d).replace(b'"receipts":{', b'"receipts":{' + encode(key) + b":{},")
    with pytest.raises(ValueError, match="duplicate JSON key"):
        import_data(raw, "native")
