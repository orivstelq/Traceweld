"""rules-v3. Inputs are scoped observations only. Scores are ordinal points."""

import itertools
from collections import defaultdict
from dataclasses import dataclass
from statistics import median
from time import perf_counter

from traceweld.reliability.signals import union_ms
from traceweld.research.contracts import Row, opaque

from .schema import Sample, Window


@dataclass(frozen=True)
class Policy:
    resources: bool = True
    temporal: bool = True
    timing: bool = True
    deployment: bool = True
    multiple: bool = True
    residual: bool = True
    penalty: bool = True
    diverse: bool = True
    cautious: bool = True
    cascade: bool = True
    confidence: bool = True
    threshold: int = 6
    max_candidates: int = 12
    margin: int = 2


def elapsed(t: float) -> float:
    return 1000 * (perf_counter() - t)


def measurements(r: Sample) -> set[str]:
    m: dict[str, float] = {k: v for k, v in r.metrics.items()}
    signals = set()
    if m.get("pool_pct", 0) >= 90:
        signals.add("pool")
    if m.get("query", 0) >= 150:
        signals.add("query")
    if m.get("queue", 0) >= 10 and m.get("queued_ms", 0) >= 100:
        signals.add("queue")
    if m.get("misses", 0) > max(5, m.get("hits", 0)):
        signals.add("cache")
    if m.get("workers_pct", 0) >= 90 and m.get("completed", 100) < 10:
        signals.add("workers")
    for key, kind in (
        ("timeouts", "timeout"),
        ("transport", "transport"),
        ("disconnects", "disconnect"),
        ("allocation_errors", "allocation"),
        ("retries", "retries"),
    ):
        if m.get(key, 0) >= (2 if key == "retries" else 1):
            signals.add(kind)
    return signals


def conflict(r: Sample, kind: str) -> bool:
    m: dict[str, float] = {k: v for k, v in r.metrics.items()}
    return (
        kind == "pool"
        and (
            m.get("connections", 0) > 0
            and m.get("active", m["connections"]) / m["connections"] < 0.75
            or "acquire" in m
            and m["acquire"] < 2
        )
    ) or (kind in ("timeout", "transport", "disconnect") and m.get("available") == 1)


def intervals(rows: list[Sample]) -> dict[str, Row]:
    index = {r.ref: r for r in rows}
    kids: dict[str, list[Sample]] = defaultdict(list)
    for r in rows:
        if r.parent:
            kids[r.parent].append(r)
    out = {}
    for r in rows:
        if r.change:
            continue
        issues = []
        spans = []
        if r.parent and r.parent not in index:
            issues.append("missing parent")
        for child in kids[r.ref]:
            offset = child.at - r.at
            if child.async_work:
                continue
            if r.trace != child.trace or offset < 0 or offset + child.ms > r.ms + 1 or child.ms >= r.ms:
                issues.append("uncertain nesting")
            spans.append((offset, offset + child.ms))
        covered = union_ms(r.ms, spans)
        if spans and r.wait is None or r.wait is not None and abs(covered - r.wait) > 1:
            issues.append("incomplete wait")
        out[r.ref] = {
            "covered": covered,
            "exclusive": None if issues or r.async_work else r.ms - covered,
            "issues": issues,
            "overlap": sum(b - a for a, b in spans) > covered + 0.01,
            "last": [
                x.ref
                for x in kids[r.ref]
                if spans
                and x.at + x.ms == max(z.at + z.ms for z in kids[r.ref] if not z.async_work)
                and not x.async_work
            ],
            "children": [x.ref for x in kids[r.ref] if not x.async_work],
        }
    return out


def episodes(rows: list[Sample]) -> Row:
    gaps = [b.at - a.at for a, b in itertools.pairwise(rows)]
    limit = median(gaps) * 1.85 if len(gaps) >= 3 else float("inf")
    last = None
    recoveries = []
    starts = []
    missing = []
    transitions = 0
    for i, r in enumerate(rows):
        if i and (gaps[i - 1] > limit or gaps[i - 1] <= 0):
            missing.append(r.ref)
            last = None
        if r.error and last is not True:
            starts.append(r.ref)
        if last is not None and r.error is not None and last != r.error:
            transitions += 1
        if last and r.error is False:
            recoveries.append(r.ref)
        last = r.error
    return {"bursts": starts, "gaps": missing, "recoveries": recoveries, "transitions": transitions}


def changes(group: list[Sample], base: list[Sample], markers: list[Sample]) -> Row:
    bad = [r for r in group if r.error]
    deployed = [m for m in markers if m.change != "rollback"]
    old = {r.version for r in base if r.version is not None}
    revised = [r for r in bad if r.version and r.version not in old]
    changed = bool(old and any(r.version and r.version not in old for r in group))
    first = min((r.at for r in bad), default=None)
    matching = [
        m
        for m in deployed
        if first is not None and m.at <= first and any(r.version == m.version for r in revised)
    ]
    selected = max(matching, key=lambda m: m.at, default=None)
    rollback = [m for m in markers if m.change == "rollback"]
    post = [r for r in group if rollback and r.at >= rollback[-1].at]
    state = "unavailable" if not deployed else "coincidental"
    if changed and bad:
        if not deployed:
            state = "unavailable"
        elif not matching or any(r.error for r in base) or any(r.error for r in post):
            state = "contradicted"
        elif len(revised) < 2 or len(base) < 3:
            state = "insufficient"
        elif sum(r.error is True for r in group if r.version in old) > 0:
            state = "plausible"
        else:
            state = "supported"
    elif first and deployed and first < min(m.at for m in deployed):
        state = "contradicted"
    return {
        "state": state,
        "changed": changed,
        "marker": selected.ref if selected else None,
        "kind": "configuration" if selected and selected.change == "configure" else "release",
        "rollback": "no recovery"
        if any(r.error for r in post)
        else "recovery observed"
        if len(post) >= 2
        else "unknown",
        "support": [r.ref for r in revised],
        "history": [r.ref for r in markers],
    }


def verify_fact(
    kind: str, r: Sample, group: list[Sample], base: list[Sample], markers: list[Sample]
) -> str:
    if kind == "causality":
        return "human review"
    if kind == "latency":
        b = [s.ms - (s.wait or 0) for s in base]
        if len(b) < 3 or not r.trace:
            return "unavailable"
        ok = r.ms - (r.wait or 0) >= max(150, 2 * median(b)) - 1
    elif kind == "intermittent":
        if len(group) < 4 or any(x.error is None for x in group):
            return "unavailable"
        indices = [i for i, x in enumerate(group) if x.error and not x.wait]
        ok = bool(
            r.error and len(indices) >= 2 and any(not x.error for x in group[indices[0] : indices[-1]])
        )
    elif kind in ("release", "configuration"):
        valid = [
            m
            for m in markers
            if m.version == r.version
            and m.change == ("configure" if kind == "configuration" else "deploy")
        ]
        if not valid or not base:
            return "unavailable"
        ok = bool(
            r.error and min(m.at for m in valid) <= r.at and all(b.version != r.version for b in base)
        )
    elif kind == "error":
        ok = bool(r.error)
    else:
        if not r.metrics:
            return "unavailable"
        ok = kind in measurements(r) and not conflict(r, kind)
    return "verified" if ok else "contradicted"


def investigate(w: Window, p: Policy = Policy()) -> Row:
    start = perf_counter()
    visible = w.visible()
    by = {r.ref: r for r in visible}
    times = intervals(visible)
    groups: dict[tuple[str, str], list[Sample]] = defaultdict(list)
    baseline: dict[tuple[str, str], list[Sample]] = defaultdict(list)
    history: dict[str, list[Sample]] = defaultdict(list)
    for r in visible:
        if r.change:
            history[r.service].append(r)
        else:
            (baseline if r.at < w.onset else groups)[r.service, r.operation].append(r)
    timing = elapsed(start)
    candidates: list[Row] = []
    symptoms = set()
    series = []
    ambiguous = False
    for (service, op), g in groups.items():
        b = baseline[service, op]
        base_ms = [x.ms for x in b]
        normal = median(base_ms) if len(b) >= 3 else None
        bm = [times[x.ref]["exclusive"] for x in b if times[x.ref]["exclusive"] is not None]
        markers = history[service] if p.deployment else []
        change = changes(g, b, markers)
        seq = episodes(g)
        change["versions"] = {
            str(v): [sum(bool(x.error) for x in g if x.version == v), sum(x.version == v for x in g)]
            for v in {x.version for x in g}
        }
        series.append(
            dict(
                before=len(b),
                before_errors=sum(bool(x.error) for x in b),
                after_errors=sum(bool(x.error) for x in g),
                median=median(x.ms for x in g),
                base=normal,
                service=service,
                operation=op,
                events=[r.ref for r in g],
                change=change,
                **seq,
            )
        )
        signals: dict[str, list[Sample]] = defaultdict(list)
        local = []
        for r in g:
            t = times[r.ref]
            direct = measurements(r)
            if p.resources:
                for kind in sorted(direct):
                    signals[kind].append(r)
            if r.error:
                signals["error"].append(r)
                if not r.wait and not t["children"] and not r.metrics.get("retries"):
                    local.append(r)
            if r.ms >= max(150, 2 * (normal or 0)):
                signals["latency"].append(r)
            if r.error or r.ms >= max(150, 2 * (normal or 0)) or direct:
                symptoms.add(r.ref)
        if change["changed"] and change["support"]:
            signals[change["kind"]] = [by[i] for i in change["support"]]
        if (
            p.temporal
            and len(local) >= 2
            and len(seq["bursts"]) >= 2
            and seq["transitions"] >= 2
            and seq["recoveries"]
            and not seq["gaps"]
        ):
            signals["intermittent"] = local
        for kind, hits in sorted(signals.items()):
            independent = list({r.trace or r.ref: r for r in hits}.values())
            minus = [r.ref for r in independent if conflict(r, kind)]
            direct_signal = kind not in ("error", "latency", "intermittent", "release", "configuration")
            reason = []
            if kind == "error":
                reason.append("No mechanism measurement")
            if kind in ("release", "configuration") and change["state"] != "supported":
                reason.append("Change evidence " + change["state"])
            if (
                kind in ("latency", "intermittent")
                and p.penalty
                and any(conflict(r, k) for r in hits for k in measurements(r))
            ):
                reason.append("Conflicting local resource signals")
            if (
                kind in ("release", "configuration")
                and p.cascade
                and any(r.wait and r.wait > r.ms * 0.7 for r in hits)
            ):
                reason.append("Possible propagation")
            if kind == "latency" and p.timing:
                independent = [
                    r
                    for r in independent
                    if times[r.ref]["exclusive"] is not None
                    and len(bm) >= 3
                    and times[r.ref]["exclusive"] >= max(150, median(bm) * 2)
                ]
                if not independent:
                    reason.append("Caller wait or missing baseline")
            if kind == "intermittent" and (len(g) < 4 or any(r.error is None for r in g)):
                reason.append("Missing transitions")
            if (
                kind in ("retries", "timeout", "intermittent")
                and p.cascade
                and any(r.wait or times[r.ref]["children"] for r in hits)
            ):
                reason.append("Possible propagation")
            if kind == "latency" and p.cautious and any(not r.metrics and r.error for r in independent):
                reason.append("Missing local measurements on failed span")
            if (
                kind == "latency"
                and p.cautious
                and independent
                and sum(
                    bool(r.metrics)
                    or bool(
                        r.log
                        and r.parent in by
                        and r.parent
                        and by[r.parent].metrics.get("retries") == 0
                        and by[r.parent].wait
                        and (by[r.parent].wait or 0) >= r.ms - 1
                        and by[r.parent].trace == r.trace
                    )
                    for r in independent
                )
                < 2
            ):
                reason.append("Resource context unavailable")
            if kind == "intermittent" and change["changed"] and p.cautious:
                reason.append("Version shift competes with episode pattern")
            if kind in ("timeout", "retries") and p.cascade and any(not r.trace for r in independent):
                reason.append("Unresolved dependency direction")
            if len(independent) < 2:
                reason.append("Need independent repeats")
            if p.cautious and (len(b) < 3 or any(r.async_work for r in hits)):
                reason.append("Insufficient comparison")
            if minus and p.penalty:
                reason.append("Conflicting measurements")
                ambiguous = True
            points = {
                "measurement": 5 if direct_signal else 2 if kind == "error" else 4,
                "requests": min(3, len(independent)),
                "timing": int(kind == "latency" and bool(independent) and p.timing),
                "history": 2
                if kind in ("release", "configuration") and change["state"] == "supported"
                else 0,
                "dependency": -4 if "Possible propagation" in reason else 0,
                "contradiction": -min(len(minus) * 2, 6) if p.penalty else 0,
                "missing": -min(3, len(reason)),
            }
            refs = [r.ref for r in independent]
            candidates.append(
                {
                    "id": opaque(service, op, kind),
                    "service": service,
                    "operation": op,
                    "kind": kind,
                    "initial": points["measurement"] + points["requests"] + int(kind == "release"),
                    "score": sum(points.values()),
                    "points": points,
                    "reason": reason,
                    "refs": refs,
                    "observed": [r.ref for r in hits],
                    "contrary": minus,
                    "marker": change["marker"] if kind in ("release", "configuration") else None,
                    "interval": [min(r.at for r in hits), max(r.at + r.ms for r in hits)],
                    "baseline": normal,
                }
            )
    generation = elapsed(start) - timing
    clock = perf_counter()
    for i, c in enumerate(sorted(candidates, key=lambda c: (-c["initial"], c["id"]))):
        c["rank"] = i + 1
    candidates.sort(key=lambda c: (bool(c["reason"]), -c["score"], c["id"]))
    shortlist = candidates[: p.max_candidates]
    chosen: list[Row] = []
    explained: set[str] = set()
    links = []
    for i, c in enumerate(shortlist):
        c["final"] = i + 1
        c["eligible"] = not c["reason"] and c["score"] >= p.threshold
        c["decision"] = "; ".join(c["reason"]) or "Below threshold"
        if not c["eligible"]:
            continue
        scope = (c["service"], c["operation"])
        if any((other["service"], other["kind"]) == (c["service"], c["kind"]) for other in chosen):
            c["decision"] = "Duplicate cause"
            continue
        if any((other["service"], other["operation"]) == scope for other in chosen):
            c["decision"] = "Redundant operation"
            continue
        if len(chosen) >= (3 if p.multiple else 1):
            c["decision"] = "Cause limit"
            continue
        # A measured resource can account for a latency or error symptom.
        rivals = [
            v
            for v in shortlist
            if (v["service"], v["operation"]) == scope
            and not v["reason"]
            and v["kind"] not in ("latency", "intermittent", "error")
        ]
        if c["kind"] in ("latency", "intermittent") and rivals:
            c["decision"] = "Local mechanism already explains symptom"
            continue
        if any(v != c and abs(v["score"] - c["score"]) < p.margin for v in rivals):
            ambiguous = True
            c["decision"] = "Competing direct evidence"
            continue
        if not set(c["refs"]) - explained and p.residual:
            c["decision"] = "No new symptom"
            continue
        chosen.append(c)
        c["decision"] = "Repeated local evidence"
        owned = set(c["refs"])
        for ref in c["refs"]:
            r = by[ref]
            for _ in range(6):
                if not r.parent or r.parent not in by or r.parent not in symptoms:
                    break
                parent = by[r.parent]
                if (
                    parent.trace != r.trace
                    or parent.at > r.at
                    or r.at + r.ms > parent.at + parent.ms + 1
                    or r.async_work
                ):
                    break
                if not (r.error and parent.error or parent.wait and parent.wait >= r.ms - 1):
                    break
                owned.add(parent.ref)
                links.append([r.ref, parent.ref, c["id"]])
                r = parent
        c["explained"] = sorted(owned)
        explained.update(owned)
    ranking = elapsed(clock)
    clock = perf_counter()
    claims = []
    for c in chosen:
        ids = sorted(c["refs"], key=lambda x: by[x].at)
        limit = 3 if c["marker"] else 4
        sampled = (
            [ids[round(i * (len(ids) - 1) / (limit - 1))] for i in range(limit)]
            if p.diverse and len(ids) > limit
            else ids[:limit]
        )
        c["citations"] = sampled + ([c["marker"]] if c["marker"] else [])
        key = (c["service"], c["operation"])
        outcomes = [
            verify_fact(c["kind"], by[i], groups[key], baseline[key], history[c["service"]])
            for i in sampled
        ]
        claims.append(
            {
                "id": opaque(c["id"], sampled),
                "candidate": c["id"],
                "category": c["kind"],
                "refs": c["citations"],
                "interval": c["interval"],
                "baseline": c["baseline"],
                "method": "observed-3",
                "result": "verified"
                if all(v == "verified" for v in outcomes)
                else "contradicted"
                if "contradicted" in outcomes
                else "unverifiable",
                "contrary": c["contrary"],
                "causal": "human review",
                "missing": c["reason"],
                "explanation": "Repeated local "
                + c["kind"]
                + " observations. Attribution requires review.",
            }
        )
    if any(c["result"] != "verified" for c in claims):
        chosen = []
        explained = set()
        links = []
        ambiguous = True
    residual = sorted(symptoms - explained)
    unexplained = defaultdict(list)
    for ref in residual:
        x = by[ref]
        unexplained[x.service, x.operation].append(ref)
    unresolved = [v for v in unexplained.values() if len(v) >= 2]
    if chosen:
        state = "partial" if (p.residual and unresolved) or ambiguous else "complete"
    else:
        state = (
            "ambiguous" if ambiguous else "insufficient" if unresolved or len(visible) < 4 else "healthy"
        )
    for c in shortlist:
        c["observability"] = "limited" if c["reason"] else "repeated"
        c["dependencies"] = [a[:2] for a in links if a[2] == c["id"]]
    penalty = (
        (
            int(bool(unresolved)) * 2
            + int(ambiguous)
            + int(any(t["issues"] for t in times.values()))
            + int(any(x["gaps"] for x in series))
        )
        if p.confidence
        else 0
    )
    check = elapsed(clock)
    return {
        "version": "rules-v3",
        "state": state,
        "roots": [[c["service"], c["kind"]] for c in chosen],
        "chosen": [c["id"] for c in chosen],
        "candidates": shortlist,
        "generated": len(candidates),
        "pruned": len(candidates) - len(shortlist),
        "eligible": sum(c["eligible"] for c in shortlist),
        "claims": claims,
        "links": links,
        "series": series,
        "unresolved": unresolved,
        "residual": residual,
        "affected": sorted({by[i].service for i in explained}),
        "support": max(0, min((c["score"] for c in chosen), default=0) - penalty),
        "tools": 0,
        "penalty": penalty,
        "request": "Inspect local measurements and span links" if unresolved or ambiguous else None,
        "ms": elapsed(start),
        "generation": generation,
        "ranking": ranking,
        "verification": check,
        "timing": timing,
    }
