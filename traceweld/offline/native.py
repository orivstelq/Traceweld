"""Explicit checkout-b1 import and an exact, one-to-one OTLP bridge."""

import re
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field

from traceweld.research.contracts import Frozen, Id, Row, encode, opaque
from traceweld.workbench.contracts import Capture
from traceweld.workbench.measure import measure

from .io import parse, require
from .otlp import Traces, key, label, parse_export

type Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Binding(Frozen):
    ref: Id
    traceId: str
    spanId: str


class Bridge(Frozen):
    version: Literal["checkout-bridge-1"]
    clock: Literal["unix"]
    unit: Literal["ms"]
    cutoff_ms: int
    export_sha256: Hash
    bindings: tuple[Binding, ...] = Field(max_length=96)
    capture: Capture


def validate_capture(c: Capture, masked: bool = False) -> None:
    w = c.window
    for s in w.records:
        require(
            all(
                x.is_integer() and 0 <= x <= 2**53 - 1
                for x in (w.start, w.onset, w.cutoff, s.at, s.ms, s.seen, s.received)
            ),
            "expected exact nonnegative millisecond clock",
        )
        require(s.trace and s.error is not None and s.ms > 0, "missing sample observation")
        require(s.log in (None, "ok"), "contradictory sample outcome")
        receipt = c.receipts[s.ref]
        if receipt.slot == "task":
            require(receipt.barrier and receipt.committed, "missing barrier receipt")
        if masked:
            require(
                (label(s.service, True) == s.service or re.fullmatch("s-[a-f0-9]{24}", s.service))
                and (label(s.operation) == s.operation or re.fullmatch("o-[a-f0-9]{24}", s.operation))
            )
    # An incomplete stream or inconsistent phase cannot enter verification.
    require(
        not set(measure(c).issues).intersection(
            {"MISSING_TELEMETRY", "CONFLICTING_EVIDENCE", "INCOMPLETE_STREAM_CONTINUITY"}
        ),
        "incomplete or contradictory checkout receipts",
    )


def check_fields(doc: Row) -> None:
    require(isinstance(doc, dict) and doc.get("source") == "checkout-b1")
    w = doc.get("window", {})
    require(isinstance(w, dict) and isinstance(w.get("records"), list) and 0 < len(w["records"]) <= 96)
    require(isinstance(doc.get("ends"), dict) and len(doc["ends"]) <= 6)
    require(isinstance(doc.get("receipts"), dict) and len(doc["receipts"]) == len(w["records"]))
    for row in w["records"]:
        require(isinstance(row, dict))
        require(type(row.get("async_work")) is bool, "missing synchronous or asynchronous evidence")
        receipt = doc["receipts"].get(row.get("ref")) if isinstance(row.get("ref"), str) else None
        require(isinstance(receipt, dict) and "lost" in receipt, "missing loss counter")
        if isinstance(receipt, dict) and receipt.get("slot") == "task":
            require("join" in receipt, "missing phase join")
        for field in ("at", "ms", "received", "seen"):
            require(type(row.get(field)) in (int, float))
    for name in ("start", "onset", "cutoff"):
        require(type(w.get(name)) in (int, float))


def mask(c: Capture) -> Capture:
    validate_capture(c)

    def token(v: str) -> str:
        return opaque("checkout", v)

    records = []
    receipts = {}
    for s in c.window.records:
        ref = token(s.ref)
        records.append(
            s.model_copy(
                update={
                    "ref": ref,
                    "service": label(s.service, True),
                    "operation": label(s.operation),
                    "parent": token(s.parent) if s.parent else None,
                    "trace": token(s.trace or ""),
                }
            )
        )
        r = c.receipts[s.ref]
        receipts[ref] = r.model_copy(
            update={
                k: token(getattr(r, k))
                for k in ("resource", "waits_for", "holder", "barrier", "committed")
                if getattr(r, k)
            }
        )
    w = c.window.model_copy(update={"records": tuple(sorted(records, key=lambda x: (x.at, x.ref)))})
    masked = Capture(window=w, receipts=receipts, ends={label(k, True): v for k, v in c.ends.items()})
    validate_capture(masked, True)
    return masked


def native(doc: Row) -> Capture:
    check_fields(doc)
    return mask(Capture.model_validate_json(encode(doc)))


def bridge(raw: bytes, sidecar: bytes) -> Capture:
    doc = parse(sidecar)
    check_fields(doc.get("capture", {}))
    b = Bridge.model_validate_json(encode(doc))
    require(b.export_sha256 == sha256(raw).hexdigest(), "sidecar source mismatch")
    facts = parse_export(parse(raw))
    match(facts, b)
    return mask(b.capture)


def match(facts: Traces, b: Bridge) -> None:
    c = b.capture
    validate_capture(c)
    require(b.cutoff_ms == c.window.cutoff and not facts.notices)
    require(len(b.bindings) == len(c.window.records) == len(facts.spans))
    mapping = {r.ref: key(r.model_dump()) for r in b.bindings}
    index = {s.ref: s for s in facts.spans}
    require(set(mapping) == c.receipts.keys() and {v[1] for v in mapping.values()} == index.keys())
    traces: dict[str, str] = {}
    for sample in c.window.records:
        trace, ref = mapping[sample.ref]
        s = index[ref]
        require(traces.setdefault(sample.trace or "", trace) == trace)
        require(
            s.trace == trace
            and s.service == label(sample.service, True)
            and s.operation == label(sample.operation)
        )
        require(s.parent == (mapping[sample.parent][1] if sample.parent else None))
        require(
            int(s.start_ns) == int(sample.at) * 1_000_000
            and int(s.end_ns) == int(sample.at + sample.ms) * 1_000_000
        )
        require(s.status == 1 and sample.error is False and not s.links and not s.events_ns)
    require(len(set(traces.values())) == len(traces))
