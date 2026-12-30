"""Timing approximations and observed episodes on the scoped tool output."""

from collections import defaultdict
from itertools import pairwise
from math import isfinite
from statistics import median

from traceweld.research.contracts import Record, Row

type Rows = dict[str, Record]


def union_ms(duration: float, children: list[tuple[float, float]]) -> float:
    if duration < 0 or not isfinite(duration):
        raise ValueError("Invalid parent")
    covered = end = 0.0
    for a, b in sorted(children):
        if not isfinite(a) or not isfinite(b) or b < a:
            raise ValueError("Invalid interval")
        right = min(duration, b)
        covered += max(0.0, right - max(end, a))
        end = max(end, right)
    return covered


def timing(rows: Rows) -> dict[str, Row]:
    children: dict[str, list[Record]] = defaultdict(list)
    index = {r.event: r for r in rows.values() if r.trace}
    if len(index) != sum(bool(r.trace) for r in rows.values()):
        raise ValueError("Duplicate span")
    for r in index.values():
        if r.parent:
            children[r.parent].append(r)
    output: dict[str, Row] = {}
    base: dict[tuple[str, str], list[float]] = defaultdict(list)
    local: dict[tuple[str, str], list[float]] = defaultdict(list)
    for r in index.values():
        if r.ms is None:
            raise ValueError("Missing duration")
        peers = children[r.event]
        intervals = []
        problems = []
        if r.parent and r.parent not in index:
            problems.append("Missing caller")
        for c in peers:
            if c.trace != r.trace or c.ms is None:
                raise ValueError("Broken relationship")
            start = (c.observed - r.observed).total_seconds() * 1000
            if start < 0 or start + c.ms > r.ms + 0.001 or c.ms >= r.ms:
                problems.append("Clock or nesting conflict")
            intervals.append((start, start + c.ms))
        covered = union_ms(r.ms, intervals)
        if r.wait_ms is None and peers:
            problems.append("Unknown synchronization")
        if r.wait_ms and (not peers or abs(covered - r.wait_ms) > 1):
            problems.append("Unaccounted wait")
        exclusive = None if problems else r.ms - covered
        if r.window == "before":
            base[r.service, r.operation].append(r.ms)
            if exclusive is not None:
                local[r.service, r.operation].append(exclusive)
        output[r.ref] = {
            "ref": r.ref,
            "ms": r.ms,
            "covered": covered,
            "exclusive": exclusive,
            "issues": problems,
            "children": [{"ref": c.ref, "start": a, "end": b} for c, (a, b) in zip(peers, intervals)],
            "overlap": sum(b - a for a, b in intervals) > covered + 0.001,
            "wait": r.wait_ms,
        }
    for ref, item in output.items():
        r = rows[ref]
        b = base[r.service, r.operation]
        e = local[r.service, r.operation]
        ex = item["exclusive"]
        item.update(
            samples=len(b),
            baseline=median(b) if len(b) >= 3 else None,
            local=median(e) if len(e) >= 3 else None,
            elevated=ex is not None and len(e) >= 3 and ex >= max(150, median(e) * 2),
            stable=ex is not None and len(e) >= 3 and abs(ex - median(e)) <= max(20, median(e) * 0.5),
        )
    # Model the part of a synchronous wait that would remain unexplained
    # without this branch. Sibling overlap alone cannot establish causation.
    for ref, item in output.items():
        r = rows[ref]
        parent = index.get(r.parent or "")
        item["path"] = "unlinked" if r.parent else "entry"
        item["unique_ms"] = None
        if parent:
            caller = output[parent.ref]
            others = [(i["start"], i["end"]) for i in caller["children"] if i["ref"] != ref]
            contribution = caller["covered"] - union_ms(caller["ms"], others)
            if caller["issues"] or not caller["wait"]:
                item["path"] = "uncertain"
            else:
                item["unique_ms"] = contribution
                item["path"] = (
                    "overlapped"
                    if contribution <= 1
                    else "stable caller"
                    if caller["stable"]
                    else "mixed timing"
                )
    return output


def episodes(group: list[Record], rows: Rows) -> Row:
    ordered = sorted({r.event: r for r in group}.values(), key=lambda r: (r.observed, r.event))
    gaps = [(b.observed - a.observed).total_seconds() for a, b in pairwise(ordered)]
    threshold = median(gaps) * 1.8 if len(gaps) >= 3 else float("inf")
    events = []
    bad = {r.parent for r in rows.values() if r.error}
    transitions = bursts = 0
    last = None
    local = []
    seen = set()
    for i, r in enumerate(ordered):
        if r.trace in seen:
            continue
        seen.add(r.trace)
        gap = i > 0 and (gaps[i - 1] > threshold or gaps[i - 1] <= 0)
        if gap:
            last = None
        if r.error and last is not True:
            bursts += 1
        if last is not None and r.error is not None and r.error != last:
            transitions += 1
        if r.error and r.event not in bad and not r.wait_ms and not r.retries:
            local.append(r.ref)
        events.append({"ref": r.ref, "gap": gap, "recovery": last is True and r.error is False})
        last = r.error
    return {"events": events, "bursts": bursts, "transitions": transitions, "local": local}


def predicate(kind: str, refs: list[str], rows: Rows) -> str:
    """Recompute from original measurements, independently of scores."""
    if len(set(refs)) != len(refs) or any(i not in rows for i in refs):
        return "invalid_reference"
    rs = [rows[i] for i in refs]
    if not rs:
        return "insufficient"
    a = rs[0]
    if any(not r.trace or r.window != "during" for r in rs):
        return "invalid_reference"
    if kind == "causal":
        return "human_review"
    if kind == "local_delay":
        if len(rs) != 1:
            return "invalid_reference"
        samples = []
        for r in rows.values():
            if (r.service, r.operation) != (a.service, a.operation) or not r.trace:
                continue
            if r.window != "before" and r != a:
                continue
            children = [s for s in rows.values() if s.parent == r.event and s.trace == r.trace]
            if r.ms is None or (children and r.wait_ms is None) or (not children and r.wait_ms):
                if a == r:
                    return "insufficient"
                continue
            if children:
                intervals = [
                    (
                        (s.observed - r.observed).total_seconds() * 1000,
                        (s.end - r.observed).total_seconds() * 1000,
                    )
                    for s in children
                ]
                if abs(union_ms(r.ms, intervals) - (r.wait_ms or 0)) > 1:
                    return "insufficient"
            if r.window == "before":
                samples.append(r.ms - (r.wait_ms or 0))
        if (
            len(samples) < 3
            or a.ms is None
            or (a.parent and not any(r.event == a.parent for r in rows.values()))
        ):
            return "insufficient"
        ok = a.ms - (a.wait_ms or 0) >= max(150, 2 * median(samples))
    elif kind == "local_bursts":
        group = sorted(
            [
                r
                for r in rows.values()
                if r.trace and (r.service, r.operation, r.window) == (a.service, a.operation, "during")
            ],
            key=lambda r: r.observed,
        )
        if len(group) < 4 or any(r.error is None for r in group):
            return "insufficient"
        if not set(rs) <= set(group):
            return "invalid_reference"
        times = [(y.observed - x.observed).total_seconds() for x, y in pairwise(group)]
        if min(times) <= 0 or max(times) > median(times) * 1.8:
            return "insufficient"
        errors = [
            i
            for i, r in enumerate(group)
            if r.error
            and not r.wait_ms
            and not r.retries
            and not any(c.error and c.parent == r.event for c in rows.values())
        ]
        ok = (
            len({group[i].trace for i in errors}) >= 2
            and any(
                b > a + 1 and any(r.error is False for r in group[a + 1 : b]) for a, b in pairwise(errors)
            )
            and all(group.index(r) in errors for r in rs)
        )
    elif kind == "sibling_signals":
        if len(rs) != 2:
            return "insufficient"
        b = rs[1]
        if not a.parent or a.parent != b.parent or a.trace != b.trace:
            return "insufficient"
        ok = a.service != b.service and all(
            (r.pool_pct or 0) >= 90
            or bool(r.disconnects or r.allocation_errors)
            or predicate("local_delay", [r.ref], rows) == "supported"
            for r in rs
        )
    else:
        return "unsupported_type"
    return "supported" if ok else "contradicted"
