"""Public v1 scorer. Labels stay on the scoring side of the boundary."""

from collections import defaultdict
from collections.abc import Iterable
from math import sqrt
from statistics import median
from time import perf_counter_ns

from traceweld.offline.core import Bundle, import_data, select
from traceweld.offline.otlp import Traces
from traceweld.research.contracts import Row, digest, encode
from traceweld.workbench.api import Mode
from traceweld.workbench.contracts import Capture, Report
from traceweld.workbench.simulator import ROWS, simulate

from .fixtures import MANIFEST, operation, ordinary, schedule, task_id

MODES: tuple[Mode, ...] = ("deterministic", "learned", "combined")


def structural(c: Capture) -> str:
    """Ignore IDs, names, jitter and magnitudes. Keep path shapes and phase changes."""
    paths: dict[tuple[str, str], list] = defaultdict(list)
    for s in c.window.visible():
        r = c.receipts[s.ref]
        if r.slot != "task":
            continue
        paths[s.service, s.operation].append(
            (
                s.at < c.window.onset,
                r.join,
                bool(r.wait and r.wait.duration),
                len(r.attempts),
                any(a.lookup.duration >= 100 for a in r.attempts),
                tuple(-1 if x is None else int(x.duration >= 100) for x in (r.query, r.flush)),
                s.ms >= 150,
                bool(r.committed),
                bool(r.holder),
            )
        )
    return digest(sorted(paths.values()))


def group(spec: Row) -> str:
    composition = "".join(sorted(set("".join(spec["lanes"])) - {"-"}))
    return f"{MANIFEST['lineage']}/{len(spec['lanes'])} lanes/{composition or 'none'}/{spec['template']}"


def quarantine(entries: Iterable[Row]) -> list[Row]:
    owners: dict[tuple[str, str], set[str]] = defaultdict(set)
    items = list(entries)
    for item in items:
        for k in ("exact", "structure", "group"):
            owners[k, item[k]].add(item["split"])
    return [
        {"id": item["id"], "split": item["split"], "collisions": hits}
        for item in items
        if (hits := [k for k in ("exact", "structure", "group") if len(owners[k, item[k]]) > 1])
    ]


def receipt_times(c: Capture, ref: str) -> dict[str, int]:
    """Independent timer arithmetic for the hand-built panel."""
    row = c.receipts[ref]
    times = {}
    if row.query:
        times["query"] = row.query.end - row.query.start
    if row.flush:
        times["journal"] = row.flush.end - row.flush.start
    if row.wait:
        times["holder"] = row.wait.end - row.wait.start
    if row.attempts:
        times["resolver"] = sum(a.lookup.end - a.lookup.start for a in row.attempts)
        times["retry"] = sum(a.backoff.end - a.backoff.start for a in row.attempts if a.backoff)
    return times


def integrity(c: Capture, r: Report) -> bool:
    by = {s.ref: s for s in c.window.records}
    episodes = {e.key: e for e in r.episodes}
    features = {d.task: d for d in r.features}
    if r.snapshot != digest(c) or not set(r.contradictions) <= by.keys():
        return False
    if r.abstention and not set(r.abstention.residual) <= by.keys():
        return False
    for f in r.features:
        if f.task not in by or by[f.task].parent != f.ingress or f.ingress not in by:
            return False
        task = by[f.task]
        base = {
            s.ref
            for s in by.values()
            if s.at < c.window.onset
            and (s.service, s.operation) == (task.service, task.operation)
            and c.receipts[s.ref].slot == "task"
        }
        if set(f.baseline) != base or len(base) != len(f.baseline):
            return False
        timers = receipt_times(c, f.task)
        prior_times = [receipt_times(c, ref) for ref in base]
        if not prior_times or f.elapsed_ms != by[f.ingress].ms:
            return False
        if f.normal_ms != median(by[by[t].parent or ""].ms for t in base):
            return False
        if f.excess != {
            k: v - max(b[k] for b in prior_times)
            for k, v in timers.items()
            if all(k in b for b in prior_times)
        }:
            return False
    if len(episodes) != len(r.episodes) or len(features) != len(r.features):
        return False
    for episode in r.episodes:
        if not set(episode.members) <= features.keys() or any(
            not features[t].symptom or features[t].operation != episode.operation for t in episode.members
        ):
            return False
    for p in r.proposals:
        if (
            p.episode not in episodes
            or not set(p.refs) <= set(episodes[p.episode].members)
            or len(p.refs) != len(set(p.refs))
        ):
            return False
    for u in r.unresolved:
        if (
            u.proposal not in r.proposals
            or not {*u.evidence.support, *u.evidence.contrary, *u.evidence.witnesses} <= by.keys()
        ):
            return False
    for claim in r.accepted:
        e = episodes.get(claim.episode)
        b = claim.evidence
        if not e or e.operation != claim.operation or b.contrary or b.missing or r.abstention:
            return False
        refs = {t for t in e.members if features[t].excess.get(claim.mechanism, 0) >= 150}
        if not any(
            p.episode == e.key and p.mechanism == claim.mechanism and set(p.refs) == refs
            for p in r.proposals
        ):
            return False
        witnesses = {
            t
            for t in refs
            if features[t].elapsed_ms - features[t].normal_ms >= 150
            and all(v <= 10 for k, v in features[t].excess.items() if k != claim.mechanism)
        }
        if (
            set(b.witnesses) != witnesses
            or len(b.witnesses) != len(witnesses)
            or len({by[t].trace for t in witnesses}) < 2
        ):
            return False
        support: set[str] = set()
        for t in refs:
            support.update((t, by[t].parent or ""))
            if owner := c.receipts[t].holder:
                support.add(owner)
            for prior in features[t].baseline:
                support.update((prior, by[prior].parent or ""))
        if not support <= by.keys() or set(b.support) != support or len(b.support) != len(support):
            return False
    return True


def expectation(spec: Row) -> set:
    if isinstance(spec["expected"], str):
        return set()
    return {
        (operation(lane), tuple(task_id(lane, i) for i in members), kind)
        for lane, members, kind in spec["expected"]
    }


def score(spec: Row, c: Capture, r: Report) -> Row:
    expected = expectation(spec)
    valid = integrity(c, r)
    episodes = {e.key: e.members for e in r.episodes}
    actual = {(p.operation, episodes.get(p.episode, ()), p.mechanism) for p in r.accepted}
    codes = r.abstention.codes if r.abstention else ()
    classification = "positive" if expected else spec["expected"]
    decision = (
        "positive"
        if actual
        else "healthy"
        if codes == ("NO_MATERIAL_SYMPTOM",)
        else "insufficient"
        if codes
        else "invalid"
    )
    exact = expected == actual and len(actual) == len(r.accepted) and classification == decision and valid
    return {
        "id": spec["id"],
        "group": group(spec),
        "reason": spec["reason"],
        "classification": classification,
        "decision": decision,
        "expected": sorted(expected),
        "actual": sorted(actual),
        "codes": codes,
        "passed": exact,
        "integrity": valid,
        "missed": bool(expected - actual),
        "proposals": len(r.proposals),
        "unaccepted": len(r.proposals) - len(r.accepted),
        "claims": len(r.accepted),
        "snapshot": r.snapshot,
        "references": [p.evidence.model_dump(mode="json") for p in r.accepted],
    }


def rate(rows: list[Row], key: str) -> Row:
    hits = sum(bool(r[key]) for r in rows)
    groups: dict[str, list[bool]] = defaultdict(list)
    for r in rows:
        groups[r["group"]].append(bool(r[key]))
    n = len(groups)
    unanimous = sum(all(v) for v in groups.values())
    bounds = None
    if n:
        z = 1.96
        p = unanimous / n
        center = (p + z * z / (2 * n)) / (1 + z * z / n)
        radius = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        bounds = [max(0, center - radius), min(1, center + radius)]
    return {
        "numerator": hits,
        "denominator": len(rows),
        "rate": hits / len(rows) if rows else None,
        "groups": n,
        "all_in_group": unanimous,
        "group_wilson95": bounds,
    }


def summarize(rows: list[Row]) -> Row:
    for r in rows:
        r.update(withheld=not r["claims"], error=not r["passed"])
    positives = [r for r in rows if r["classification"] == "positive"]
    controls = [r for r in rows if r["classification"] != "positive"]
    claims = [r for r in rows if r["claims"]]
    return {
        "exact": rate(rows, "passed"),
        "positive_exact": rate(positives, "passed"),
        "false_claims": rate(controls, "claims"),
        "coverage": rate(rows, "claims"),
        "selective_error": rate(claims, "error"),
        "correct_withholding": rate(controls, "withheld"),
        "healthy": rate([r for r in controls if r["classification"] == "healthy"], "passed"),
        "insufficient": rate([r for r in controls if r["classification"] == "insufficient"], "passed"),
        "missed_positives": rate(positives, "missed"),
        "reference_integrity": rate(claims, "integrity"),
        "proposals": sum(r["proposals"] for r in rows),
        "unaccepted": sum(r["unaccepted"] for r in rows),
        "latency_ns": sum(r["latency_ns"] for r in rows),
        "windows": len(rows),
    }


def observable(spec: Row, b: Bundle) -> bool:
    if (
        b.level != "observation"
        or b.report is not None
        or b.timing is None
        or b.disposition != "descriptive"
    ):
        return False
    if not isinstance(b.facts, Traces) or b.selection or b.mode:
        return False
    bars = b.timing.waterfall
    if [s.ref for s in b.facts.spans] != [bar.ref for bar in bars]:
        return False
    if len(bars) != len(spec["parent"]):
        return False
    expected = {(bars[p].ref, bars[i].ref) for i, p in enumerate(spec["parent"]) if p is not None}
    ops = b.timing.operations
    durations = [end - start for start, end in zip(spec["start"], spec["end"], strict=True)]
    return (
        set(b.timing.dependencies) == expected
        and len(b.timing.dependencies) == len(expected)
        and len(ops) == 1
        and ops[0].operation == "catalog"
        and int(ops[0].min_ns) == min(durations)
        and int(ops[0].max_ns) == max(durations)
        and ops[0].count == len(bars)
        and int(ops[0].median_low_ns) == sorted(durations)[(len(bars) - 1) // 2]
        and [int(t.offset_ns) for t in bars] == spec["start"]
        and [int(t.duration_ns) for t in bars] == durations
        and [int(t.child_union_ns) for t in bars] == spec["union"]
    )


def evaluate() -> Row:
    cases = []
    panel = []
    entries = []
    for row in ROWS:
        for family in (*range(10), 21):
            c = simulate(family, row)
            entries.append(
                {
                    "split": "known",
                    "id": f"{row}-{family}",
                    "exact": digest(c),
                    "structure": structural(c),
                    "group": "simulator/" + row,
                }
            )
    for spec in MANIFEST["cases"]:
        c = schedule([list(path) for path in spec["lanes"]], spec.get("fault", ""))
        panel.append((spec, c))
        entries.append(
            {
                "split": "challenge",
                "id": spec["id"],
                "exact": digest(c),
                "structure": structural(c),
                "group": group(spec),
            }
        )
    collisions = quarantine(entries)
    excluded = {x["id"] for x in collisions}
    for spec, c in panel:
        if spec["id"] in excluded:
            continue
        symptomatic = any(ch != "-" for path in spec["lanes"] for ch in path)
        start = perf_counter_ns()
        alarm = any(
            s.service == "gateway" and s.at >= c.window.onset and s.ms >= 150 for s in c.window.records
        )
        cases.append(
            {
                "id": spec["id"],
                "mode": "timing",
                "group": group(spec),
                "latency_ns": perf_counter_ns() - start,
                "snapshot": digest(c),
                "expected_delay": symptomatic,
                "observed_delay": alarm,
                "passed": alarm == symptomatic,
            }
        )
        for mode in MODES:
            start = perf_counter_ns()
            report, selection = select(c, mode)
            elapsed = perf_counter_ns() - start
            cases.append(
                dict(
                    mode=mode,
                    latency_ns=elapsed,
                    observed_delay=bool(report.episodes),
                    expected_delay=symptomatic,
                    filtered=len(selection.filtered_out),
                    **score(spec, c, report),
                )
            )
    for spec in MANIFEST["traces"]:
        raw = encode(ordinary(spec))
        start = perf_counter_ns()
        b = import_data(raw, origin="synthetic")
        cases.append(
            {
                "id": spec["id"],
                "mode": "observation",
                "group": "otlp/" + spec["id"],
                "latency_ns": perf_counter_ns() - start,
                "passed": observable(spec, b),
                "timing": b.timing.model_dump() if b.timing else None,
                "reason": spec["reason"],
            }
        )
    metrics = {}
    for arm in (*MODES, "timing", "observation"):
        rows = [r for r in cases if r["mode"] == arm]
        metrics[arm] = summarize(rows) if arm in MODES else {"exact": rate(rows, "passed")}
        if arm != "observation":
            metrics[arm]["delay_detection"] = rate(
                [dict(r, correct=r["observed_delay"] == r["expected_delay"]) for r in rows], "correct"
            )
    return {
        "version": MANIFEST["version"],
        "manifest": digest(MANIFEST),
        "exposure": MANIFEST["exposure"],
        "cases": cases,
        "screened": len(entries),
        "fingerprints": entries,
        "quarantine": collisions,
        "metrics": metrics,
        "passed": not collisions
        and len(cases) == 4 * len(panel) + len(MANIFEST["traces"])
        and all(r["passed"] for r in cases),
    }
