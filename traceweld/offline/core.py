"""Shared offline import, replay and bundle validation."""

from hashlib import sha256
from typing import Literal, cast

from traceweld.research.contracts import Frozen, digest, encode
from traceweld.workbench.api import FIT, Mode
from traceweld.workbench.contracts import Capture, Hypothesis, Report
from traceweld.workbench.measure import measure, segment
from traceweld.workbench.ranking import order
from traceweld.workbench.verify import rank, verify

from .io import OUTPUT, bounded, parse, require
from .native import Hash, bridge, native, validate_capture
from .otlp import Timing, Traces, describe, parse_export

type Origin = Literal["user", "instrumented-demo", "synthetic"]


class Source(Frozen):
    sha256: Hash
    sidecar_sha256: Hash | None = None
    origin: Origin
    adapter: Literal["otlp-json-1", "checkout-b1-1", "checkout-bridge-1"]


class Selection(Frozen):
    rules: tuple[Hypothesis, ...]
    filtered_out: tuple[Hypothesis, ...]
    upstream_absent: tuple[tuple[str, str], ...]


class Bundle(Frozen):
    version: Literal["traceweld-bundle-1"] = "traceweld-bundle-1"
    source: Source
    content_sha256: Hash
    level: Literal["observation", "checkout-b1"]
    facts: Traces | Capture
    quality: tuple[str, ...]
    timing: Timing | None
    mode: Mode | None
    selection: Selection | None
    report: Report | None
    disposition: Literal["descriptive", "accepted", "no-material-symptom", "withheld"]


def select(c: Capture, mode: Mode) -> tuple[Report, Selection]:
    a = measure(c)
    segment(a, c)
    rules = rank(a)
    learned, combined, _ = order(a, rules, FIT)
    chosen = {"deterministic": rules, "learned": learned, "combined": combined}[mode]
    report = verify(c, chosen)
    hits = {d.task: d.excess for d in a.features}
    expected = {(e.key, k) for e in a.episodes for t in e.members for k, v in hits[t].items() if v >= 150}
    upstream = expected - {(p.episode, p.mechanism) for p in rules}
    return report, Selection(
        rules=rules,
        filtered_out=tuple(p for p in rules if p not in chosen),
        upstream_absent=tuple(sorted(upstream)),
    )


def replay(source: Source, facts: Traces | Capture, mode: Mode = "deterministic") -> Bundle:
    require((source.adapter == "checkout-bridge-1") == bool(source.sidecar_sha256))
    if isinstance(facts, Traces):
        require(source.adapter == "otlp-json-1" and mode == "deterministic", "trace-only has no proposer")
        notes, timing = describe(facts)
        return Bundle(
            source=source,
            content_sha256=digest(facts),
            level="observation",
            facts=facts,
            quality=notes,
            timing=timing,
            mode=None,
            selection=None,
            report=None,
            disposition="descriptive",
        )
    require(source.adapter != "otlp-json-1")
    validate_capture(facts, True)
    require(tuple(facts.window.visible()) == facts.window.records)
    report, selection = select(facts, mode)
    codes = report.abstention.codes if report.abstention else ()
    return Bundle(
        source=source,
        content_sha256=digest(facts),
        level="checkout-b1",
        facts=facts,
        quality=codes,
        timing=None,
        mode=mode,
        selection=selection,
        report=report,
        disposition="accepted"
        if report.accepted
        else "no-material-symptom"
        if codes == ("NO_MATERIAL_SYMPTOM",)
        else "withheld",
    )


def import_data(
    raw: bytes,
    kind: Literal["otlp", "native"] = "otlp",
    sidecar: bytes | None = None,
    origin: Origin = "user",
) -> Bundle:
    require(kind in ("otlp", "native") and not (kind == "native" and sidecar is not None))
    if sidecar is not None:
        adapter = "checkout-bridge-1"
        facts: Traces | Capture = bridge(raw, sidecar)
    elif kind == "native":
        adapter = "checkout-b1-1"
        facts = native(parse(raw))
    else:
        adapter = "otlp-json-1"
        facts = parse_export(parse(raw))
    source = Source.model_validate(
        {
            "sha256": sha256(raw).hexdigest(),
            "sidecar_sha256": sha256(sidecar).hexdigest() if sidecar is not None else None,
            "origin": origin,
            "adapter": adapter,
        }
    )
    bundle = replay(source, facts)
    bounded(bundle)
    return bundle


def dump(bundle: Bundle) -> bytes:
    return bounded({"bundle": bundle.model_dump(mode="json"), "checksum": digest(bundle)})


def load(raw: bytes) -> Bundle:
    obj = parse(raw, OUTPUT)
    require(
        obj.keys() == {"bundle", "checksum"} and digest(obj["bundle"]) == obj["checksum"],
        "bundle checksum mismatch",
    )
    item = obj["bundle"]
    require(isinstance(item, dict) and item.get("version") == "traceweld-bundle-1")
    source = Source.model_validate_json(encode(item.get("source")))
    model = Traces if source.adapter == "otlp-json-1" else Capture
    facts = model.model_validate_json(encode(item.get("facts")))
    mode = item.get("mode") or "deterministic"
    require(mode in ("deterministic", "learned", "combined"))
    result = replay(source, facts, cast(Mode, mode))
    require(digest(result) == obj["checksum"], "bundle does not reproduce")
    return result
