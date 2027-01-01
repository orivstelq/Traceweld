"""OTLP JSON subset. Discard private fields at the adapter boundary."""

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Annotated, Literal, cast

from pydantic import Field

from traceweld.research.contracts import Frozen, Id, Row, digest, opaque

from .io import require

SPANS = 1024
ATTRIBUTES = 4096
PER_RECORD = 64
AUXILIARY = 2048
UINT64 = 2**64 - 1

type Notice = Literal["dropped_attributes", "dropped_events", "dropped_links", "duplicate_span"]
type Nano = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,19})$")]
type Label = Annotated[
    str,
    Field(
        pattern=r"^(gateway|inventory|payments|reserve|commit|compact|demo-shop|checkout|catalog|[so]-[a-f0-9]{24})$"
    ),
]


class Span(Frozen):
    ref: Id
    trace: Id
    parent: Id | None
    links: tuple[Id, ...] = Field(max_length=PER_RECORD)
    service: Label
    operation: Label
    kind: int = Field(ge=0, le=5)
    status: int = Field(ge=0, le=2)
    start_ns: Nano
    end_ns: Nano
    events_ns: tuple[Nano, ...] = Field(max_length=PER_RECORD)


class Traces(Frozen):
    spans: tuple[Span, ...] = Field(min_length=1, max_length=SPANS)
    notices: tuple[Notice, ...]


class Operation(Frozen):
    service: Label
    operation: Label
    kind: int
    count: int
    min_ns: Nano
    median_low_ns: Nano
    max_ns: Nano


class Bar(Frozen):
    ref: Id
    offset_ns: Nano
    duration_ns: Nano
    child_union_ns: Nano


class Timing(Frozen):
    dependencies: tuple[tuple[Id, Id], ...]
    operations: tuple[Operation, ...]
    waterfall: tuple[Bar, ...]


def label(value: str, service: bool = False) -> str:
    public = (
        ("gateway", "inventory", "payments", "demo-shop")
        if service
        else ("reserve", "commit", "compact", "checkout", "catalog")
    )
    return value if value in public else ("s-" if service else "o-") + opaque("label", value)


def obj(v: object) -> Row:
    require(isinstance(v, dict))
    return cast(Row, v)


def array(v: object, limit: int = PER_RECORD) -> list:
    require(isinstance(v, list) and len(v) <= limit, "array invalid or over budget")
    return cast(list, v)


def string(v: object) -> str:
    require(isinstance(v, str) and len(v) <= 4096)
    return str(v)


def integer(v: object, maximum: int = UINT64, minimum: int = 0, decimal: bool = True) -> int:
    if decimal and isinstance(v, str):
        require(re.fullmatch(r"-?(0|[1-9][0-9]{0,19})", v))
        v = int(v)
    require(type(v) is int and minimum <= v <= maximum)
    return cast(int, v)


def identity(v: object, size: int) -> str:
    s = string(v).lower()
    require(len(s) == size and re.fullmatch("[0-9a-f]+", s) and int(s, 16) != 0, "invalid OTLP identity")
    return s


def key(record: Row) -> tuple[str, str]:
    trace = identity(record.get("traceId"), 32)
    span = identity(record.get("spanId"), 16)
    return opaque("trace", trace), opaque("span", trace, span)


@dataclass
class Budget:
    attributes: int = 0
    auxiliary: int = 0
    records: int = 0

    def attrs(self, record: Row, notes: set[str]) -> dict[str, Row]:
        pairs = array(record.get("attributes", []))
        self.attributes += len(pairs)
        require(self.attributes <= ATTRIBUTES, "attribute budget exceeded")
        if integer(record.get("droppedAttributesCount", 0), 2**32 - 1, decimal=False):
            notes.add("dropped_attributes")
        values = {}
        for item in pairs:
            name = string(obj(item).get("key"))
            require(name and name not in values)
            value = obj(item.get("value"))
            known = value.keys() & {
                "stringValue",
                "intValue",
                "doubleValue",
                "boolValue",
                "bytesValue",
                "arrayValue",
                "kvlistValue",
            }
            require(len(known) == 1, "unsupported attribute")
            field = known.pop()
            v = value[field]
            if field == "stringValue":
                string(v)
            elif field == "intValue":
                v = integer(v, 2**63 - 1, -(2**63))
            elif field == "boolValue":
                require(type(v) is bool)
            elif field == "doubleValue":
                require((type(v) is int or isinstance(v, float)) and abs(v) <= 1.7976931348623157e308)
            else:
                require(False, "unsupported attribute")
            values[name] = {field: v}
        return values


def parse_export(doc: Row) -> Traces:
    budget = Budget()
    notes: set[str] = set()
    rows: dict[str, Span] = {}
    signatures: dict[str, str] = {}
    for resource in array(doc.get("resourceSpans"), SPANS):
        meta = obj(obj(resource).get("resource", {}))
        attrs = budget.attrs(meta, notes)
        service = string(attrs["service.name"].get("stringValue")) if "service.name" in attrs else ""
        resource_id = digest(
            [attrs, meta.get("droppedAttributesCount", 0), string(resource.get("schemaUrl", ""))]
        )
        for scope in array(resource.get("scopeSpans"), SPANS):
            info = obj(obj(scope).get("scope", {}))
            meta_id = digest(
                [
                    resource_id,
                    budget.attrs(info, notes),
                    info.get("droppedAttributesCount", 0),
                    string(info.get("name", "")),
                    string(info.get("version", "")),
                    string(scope.get("schemaUrl", "")),
                ]
            )
            items = array(scope.get("spans"), SPANS)
            budget.records += len(items)
            require(budget.records <= SPANS, "span budget exceeded")
            for item in items:
                s = obj(item)
                trace, ref = key(s)
                parent = s.get("parentSpanId", "")
                if parent != "":
                    parent = opaque("span", s["traceId"].lower(), identity(parent, 16))
                start = integer(s.get("startTimeUnixNano"))
                end = integer(s.get("endTimeUnixNano"))
                require(0 < start <= end, "invalid span interval")
                name = string(s.get("name"))
                require(name)
                attributes = budget.attrs(s, notes)
                links = array(s.get("links", []))
                events = array(s.get("events", []))
                budget.auxiliary += len(links) + len(events)
                require(budget.auxiliary <= AUXILIARY, "link/event budget exceeded")
                for field, warning in (
                    ("droppedLinksCount", "dropped_links"),
                    ("droppedEventsCount", "dropped_events"),
                ):
                    if integer(s.get(field, 0), 2**32 - 1, decimal=False):
                        notes.add(warning)
                link_ids = []
                event_ids = []
                for link in links:
                    link_ids.append(
                        digest(
                            [
                                key(obj(link)),
                                budget.attrs(link, notes),
                                link.get("flags", 0),
                                link.get("traceState", ""),
                                link.get("droppedAttributesCount", 0),
                            ]
                        )
                    )
                for event in events:
                    require(string(obj(event).get("name")))
                    event_ids.append(
                        digest(
                            [
                                event["name"],
                                integer(event.get("timeUnixNano")),
                                budget.attrs(event, notes),
                                event.get("droppedAttributesCount", 0),
                            ]
                        )
                    )
                for part in [s, *links]:
                    integer(part.get("flags", 0), 2**32 - 1, decimal=False)
                    string(part.get("traceState", ""))
                status = obj(s.get("status", {}))
                string(status.get("message", ""))
                span = Span(
                    ref=ref,
                    trace=trace,
                    parent=parent or None,
                    links=tuple(sorted(key(link)[1] for link in links)),
                    service=label(service, True),
                    operation=label(name),
                    start_ns=str(start),
                    end_ns=str(end),
                    kind=integer(s.get("kind", 0), 5, decimal=False),
                    status=integer(status.get("code", 0), 2, decimal=False),
                    events_ns=tuple(
                        str(t) for t in sorted(integer(e.get("timeUnixNano")) for e in events)
                    ),
                )
                # Compare private metadata in memory only, before deduplication.
                fingerprint = digest(
                    [
                        span.model_dump(),
                        meta_id,
                        attributes,
                        sorted(link_ids),
                        sorted(event_ids),
                        status.get("message", ""),
                        s.get("droppedEventsCount", 0),
                        s.get("droppedLinksCount", 0),
                        s.get("droppedAttributesCount", 0),
                        s.get("flags", 0),
                        s.get("traceState", ""),
                    ]
                )
                if ref in rows:
                    require(fingerprint == signatures[ref], "conflicting duplicate span")
                    notes.add("duplicate_span")
                signatures[ref] = fingerprint
                rows[ref] = span
    require(rows, "no spans")
    return Traces(
        spans=tuple(sorted(rows.values(), key=order)),
        notices=cast(tuple[Notice, ...], tuple(sorted(notes))),
    )


def order(s: Span) -> tuple[str, int, str]:
    return s.trace, int(s.start_ns), s.ref


def describe(facts: Traces) -> tuple[tuple[str, ...], Timing]:
    spans = facts.spans
    index = {s.ref: s for s in spans}
    require(len(index) == len(spans) and tuple(sorted(spans, key=order)) == spans)
    require(tuple(sorted(set(facts.notices))) == facts.notices)
    notes = set(facts.notices) | {"window_completeness_unknown", "receipt_order_unknown"}
    groups: dict[tuple[str, str, int], list[int]] = defaultdict(list)
    children: dict[str, list[tuple[int, int]]] = defaultdict(list)
    origins: dict[str, int] = {}
    edges = []
    done: set[str] = set()
    aux = 0
    for s in spans:
        start, end = int(s.start_ns), int(s.end_ns)
        if s.service == label("", True):
            notes.add("service_unknown")
        require(0 < start <= end <= UINT64)
        aux += len(s.links) + len(s.events_ns)
        require(aux <= AUXILIARY and tuple(sorted(s.links)) == s.links)
        times = list(map(int, s.events_ns))
        require(times == sorted(times) and all(t <= UINT64 for t in times))
        if any(not start <= t <= end for t in times):
            notes.add("event_outside_span")
        if any(link not in index for link in s.links):
            notes.add("external_link")
        origins.setdefault(s.trace, start)
        groups[s.service, s.operation, s.kind].append(end - start)
        if s.parent:
            p = index.get(s.parent)
            if not p:
                notes.add("missing_parent")
                continue
            require(p.trace == s.trace)
            if start < int(p.start_ns) or end > int(p.end_ns):
                notes.add("possible_clock_skew_or_async")
            edges.append((p.ref, s.ref))
            children[p.ref].append((start, end))
            path: set[str] = set()
            node: Span | None = s
            while node and node.ref not in done:
                if node.ref in path:
                    notes.add("parent_cycle")
                    break
                path.add(node.ref)
                node = index.get(node.parent or "")
            done.update(path)
    bars = []
    for s in spans:
        start, end = int(s.start_ns), int(s.end_ns)
        if s.service == label("", True):
            notes.add("service_unknown")
        cursor = start
        covered = 0
        for left, right in sorted(children[s.ref]):
            covered += max(0, min(end, right) - max(cursor, left))
            cursor = max(cursor, right)
        bars.append(
            Bar(
                ref=s.ref,
                offset_ns=str(start - origins[s.trace]),
                duration_ns=str(end - start),
                child_union_ns=str(covered),
            )
        )
    ops = tuple(
        Operation(
            service=svc,
            operation=name,
            kind=k,
            count=len(v),
            min_ns=str(min(v)),
            median_low_ns=str(sorted(v)[(len(v) - 1) // 2]),
            max_ns=str(max(v)),
        )
        for (svc, name, k), v in sorted(groups.items())
    )
    return tuple(sorted(notes)), Timing(dependencies=tuple(edges), operations=ops, waterfall=tuple(bars))
