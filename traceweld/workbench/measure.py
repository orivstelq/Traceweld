"""Reconstruct the scoped path from immutable samples and side receipts alone."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from statistics import median

from traceweld.reliability.signals import union_ms
from traceweld.research.contracts import opaque
from traceweld.robustness.schema import Sample

from .contracts import KINDS, Capture, DerivedFeature, Episode, Kind, ObservationRecord

GUIDE = {
    "INCOMPLETE_STREAM_CONTINUITY": "Compare producer and consumer sequence receipts with both stream boundaries.",
    "MISSING_TELEMETRY": "Capture every phase timer, the original owner lease and the caller wait.",
    "CONFLICTING_EVIDENCE": "Reconcile span counters, timer order, lease ownership and caller clocks.",
    "UNMEASURED_CONFOUNDER": "Measure blocking versus asynchronous completion and account for remaining self time.",
    "AMBIGUOUS_MECHANISM": "Observe two independent requests per mechanism with the other phases at baseline.",
    "EPISODE_BOUNDARY_UNCERTAIN": "Observe repeated effects and two consecutive comparable recovery requests.",
    "UNEXPLAINED_SYMPTOMS": "Trace every remaining slow request to a measured, repeated dependency.",
    "MISSING_PROPOSAL": "Inspect the omitted phase and its request references.",
    "NO_MATERIAL_SYMPTOM": "No material ingress delay in this capture. Keep monitoring within scope.",
}


@dataclass
class Analysis:
    features: list[DerivedFeature] = field(default_factory=list)
    episodes: list[Episode] = field(default_factory=list)
    issues: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))

    def issue(self, code: str, ref: str) -> None:
        self.issues[code].add(ref)


def available(r: ObservationRecord) -> set[Kind]:
    result: set[Kind] = set()
    if r.wait:
        result.add("holder")
    if r.query:
        result.add("query")
    if r.flush:
        result.add("journal")
    if r.attempts:
        result.update(("resolver", "retry"))
    return result


def phases(r: ObservationRecord) -> dict[Kind, int]:
    return {
        "query": r.query.duration if r.query else 0,
        "resolver": sum(a.lookup.duration for a in r.attempts),
        "retry": sum(a.backoff.duration for a in r.attempts if a.backoff),
        "journal": r.flush.duration if r.flush else 0,
        "holder": r.wait.duration if r.wait else 0,
    }


def check_task(a: Analysis, c: Capture, s: Sample, by: dict[str, Sample]) -> tuple[float, float]:
    r = c.receipts[s.ref]

    def fail(code: str = "CONFLICTING_EVIDENCE") -> None:
        a.issue(code, s.ref)

    q, j, w = r.query, r.flush, r.wait
    if not q or not j or not w or not r.attempts:
        fail("MISSING_TELEMETRY")
        return 0, 0
    if not r.barrier or r.committed != r.barrier:
        fail("UNMEASURED_CONFOUNDER")
    if (
        w.start
        or s.metrics.get("query") != q.duration
        or s.metrics.get("retries") != len(r.attempts) - 1
        or s.metrics.get("queue_wait") != w.duration
        or s.metrics.get("cpu_pct") != r.cpu_pct
    ):
        fail()
    if w.duration or r.holder:
        owner = by.get(r.holder or "")
        if not owner:
            fail("MISSING_TELEMETRY")
        else:
            o = c.receipts[owner.ref]
            if (
                not w.duration
                or o.slot != "scheduled"
                or not owner.async_work
                or owner.service != s.service
                or not owner.trace
                or owner.trace == s.trace
                or o.resource != r.resource
                or not o.lease
                or owner.at + o.lease.start > s.at
                or owner.at + o.lease.end != s.at + w.end
            ):
                fail()
    cursor = w.end
    parts = [w, q, j]
    for n, attempt in enumerate(r.attempts, 1):
        if attempt.number != n or attempt.lookup.start != cursor:
            fail()
        parts.append(attempt.lookup)
        cursor = attempt.lookup.end
        if n < len(r.attempts):
            if attempt.result != "temporary" or not attempt.backoff or attempt.backoff.start != cursor:
                fail()
            else:
                cursor = attempt.backoff.end
                parts.append(attempt.backoff)
        elif attempt.result != "ok" or attempt.backoff:
            fail()
    if q.start != cursor or j.start != (cursor if r.join == "all" else q.end):
        fail()
    if any(x.end < x.start or x.end > s.ms for x in parts):
        fail()
        return 0, 0
    measured = union_ms(s.ms, [(x.start, x.end) for x in parts])
    return measured, sum(x.duration for x in parts) - measured


def measure(c: Capture) -> Analysis:
    a = Analysis()
    rows = c.window.visible()
    by = {s.ref: s for s in rows}
    counts: Counter[str] = Counter()
    roots: set[str] = set()
    used: set[str] = set()
    tasks: dict[str, list[Sample]] = defaultdict(list)
    values: dict[str, tuple[float, float]] = {}
    scheduled = [s for s in rows if c.receipts[s.ref].slot == "scheduled"]
    barriers: set[str] = set()
    for s in rows:
        r = c.receipts[s.ref]
        if r.slot == "task":
            if r.barrier and r.barrier in barriers:
                a.issue("CONFLICTING_EVIDENCE", s.ref)
            if r.barrier:
                barriers.add(r.barrier)
            for other in scheduled:
                lease = c.receipts[other.ref]
                if (
                    lease.slot == "scheduled"
                    and lease.resource == r.resource
                    and lease.lease
                    and other.at + lease.lease.start <= s.at < other.at + lease.lease.end
                    and r.holder != other.ref
                ):
                    a.issue("CONFLICTING_EVIDENCE", s.ref)
                    a.issue("CONFLICTING_EVIDENCE", other.ref)
        if (
            (
                r.slot != "task"
                and (r.query or r.flush or r.attempts or r.holder or r.barrier or r.committed)
            )
            or (r.slot != "scheduled" and r.lease)
            or (r.slot != "ingress" and r.waits_for)
            or (r.slot == "scheduled" and r.wait)
        ):
            a.issue("CONFLICTING_EVIDENCE", s.ref)
        counts[s.service] += 1
        if r.producer != counts[s.service] or r.consumer != r.producer or r.lost:
            a.issue("INCOMPLETE_STREAM_CONTINUITY", s.ref)
        if not s.trace or s.error is not False or s.change or s.ms <= 0:
            a.issue("CONFLICTING_EVIDENCE", s.ref)
        if r.slot != "task":
            if s.trace in roots or s.parent:
                a.issue("CONFLICTING_EVIDENCE", s.ref)
            roots.add(s.trace or "")
            if r.slot == "scheduled":
                if not s.async_work or not r.lease or not (r.lease.start < r.lease.end <= s.ms):
                    a.issue("CONFLICTING_EVIDENCE", s.ref)
            elif s.async_work or s.service != "gateway" or r.waits_for not in by:
                a.issue("MISSING_TELEMETRY", s.ref)
            continue
        p = by.get(s.parent or "")
        if not p:
            a.issue("MISSING_TELEMETRY", s.ref)
            continue
        parent = c.receipts[p.ref]
        if (
            p.ref in used
            or s.async_work
            or parent.slot != "ingress"
            or p.operation != s.operation
            or s.trace != p.trace
            or parent.waits_for != s.ref
            or parent.resource != r.resource
            or not parent.wait
            or p.wait != s.ms
            or p.at + parent.wait.start != s.at
            or parent.wait.duration != s.ms
            or parent.wait.end > p.ms
        ):
            a.issue("CONFLICTING_EVIDENCE", s.ref)
        used.add(p.ref)
        values[s.ref] = check_task(a, c, s, by)
        tasks[s.service + " / " + s.operation].append(s)
    for s in rows:
        if counts[s.service] != c.ends[s.service]:
            a.issue("INCOMPLETE_STREAM_CONTINUITY", s.ref)
        if c.receipts[s.ref].slot == "ingress" and s.ref not in used:
            a.issue("MISSING_TELEMETRY", s.ref)
    if not tasks:
        a.issue("MISSING_TELEMETRY", rows[0].ref)
    for op, group in tasks.items():
        b = [s for s in group if s.at < c.window.onset]
        if len(b) < 3 or len(b) == len(group):
            a.issue("MISSING_TELEMETRY", group[0].ref)
            continue
        normal = median(by[s.parent or ""].ms for s in b)
        mad = median(abs(by[s.parent or ""].ms - normal) for s in b)
        if normal >= 150 or mad > 15:
            a.issue("UNMEASURED_CONFOUNDER", b[0].ref)
        observed = set(KINDS)
        for sample in b:
            observed &= available(c.receipts[sample.ref])
        base = {k: max(phases(c.receipts[s.ref])[k] for s in b) for k in KINDS}
        max_self = max(s.ms - values[s.ref][0] for s in b)
        max_tail = max(by[s.parent or ""].ms - s.ms for s in b)
        for s in group:
            p = by[s.parent or ""]
            if (
                c.receipts[s.ref].join != c.receipts[b[0].ref].join
                or c.receipts[s.ref].resource != c.receipts[b[0].ref].resource
            ):
                a.issue("CONFLICTING_EVIDENCE", s.ref)
            if s in b:
                continue
            measured, overlap = values[s.ref]
            unexplained = max(0.0, s.ms - measured - max_self) + max(0.0, p.ms - s.ms - max_tail)
            if unexplained > 0:
                a.issue("UNMEASURED_CONFOUNDER", s.ref)
            durations = phases(c.receipts[s.ref])
            a.features.append(
                DerivedFeature(
                    operation=op,
                    task=s.ref,
                    ingress=p.ref,
                    baseline=tuple(t.ref for t in b),
                    normal_ms=normal,
                    elapsed_ms=p.ms,
                    exclusive_ms=p.ms - s.ms,
                    measured_ms=measured,
                    overlap_ms=overlap,
                    unknown_ms=unexplained,
                    symptom=p.ms >= max(150, 2 * normal, normal + 6 * mad),
                    excess={
                        k: float(durations[k] - base[k])
                        for k in KINDS
                        if k in observed & available(c.receipts[s.ref])
                    },
                )
            )
    return a


def segment(a: Analysis, c: Capture, collapse: bool = False) -> None:
    by = {s.ref: s for s in c.window.records}
    for op in sorted({d.operation for d in a.features}):
        path = [d for d in a.features if d.operation == op]
        indices = [i for i, d in enumerate(path) if d.symptom]
        bursts: list[list[int]] = []
        for i in indices:
            if not bursts or (not collapse and i - bursts[-1][-1] > 2):
                bursts.append([])
            bursts[-1].append(i)
        for burst in bursts:
            first, last = burst[0], burst[-1]
            hit = tuple(path[i].task for i in burst)
            if len(hit) < 2 or last + 2 >= len(path):
                a.issue("EPISODE_BOUNDARY_UNCERTAIN", hit[0])
            prev = path[first - 1].task if first else path[0].baseline[-1]
            multiple = [
                d for d in (path[i] for i in burst) if sum(v >= 150 for v in d.excess.values()) > 1
            ]
            a.episodes.append(
                Episode(
                    key=opaque(op, hit),
                    operation=op,
                    members=hit,
                    onset=(by[prev].at + by[prev].ms, by[hit[0]].at),
                    recovery=(by[hit[-1]].at + by[hit[-1]].ms, by[path[last + 1].task].at)
                    if last + 2 < len(path)
                    else None,
                    relation=(
                        "unresolved"
                        if len(hit) < 2
                        else "single"
                        if not multiple
                        else "overlap"
                        if any(d.overlap_ms > 20 for d in multiple)
                        else "serial"
                    ),
                )
            )
