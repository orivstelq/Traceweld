"""Rules v3.1, a conservative patch over the frozen v3 investigator."""

import itertools
from collections import defaultdict
from statistics import median
from time import perf_counter

from .research.contracts import Row
from .robustness.engine import investigate as frozen
from .robustness.engine import measurements
from .robustness.schema import Sample, Window


def rollback_assessment(before: list[Sample], during: list[Sample], markers: list[Sample]) -> Row:
    """Describe observed change and recovery windows without asserting causation."""
    rollbacks = [r for r in markers if r.change == "rollback"]
    if not rollbacks:
        return {"recovery": "unverified", "association": "no rollback observed"}
    marker = rollbacks[-1]
    post = [r for r in during if r.at >= marker.at]
    prior = [r for r in during if r.at < marker.at]
    base = median(r.ms for r in before) if len(before) >= 3 else None

    def degraded(r: Sample) -> bool:
        return bool(r.error or measurements(r) or (base is not None and r.ms >= max(150, 2 * base)))

    bad = [r for r in post if degraded(r)]
    active = [r for r in post if r.version != marker.version]
    if bad:
        recovery = "persistent degradation"
        association = "weakened by post-rollback symptoms"
    elif (
        len({r.trace for r in post if r.trace}) < 3
        or base is None
        or active
        or any(r.error is None for r in post)
    ):
        recovery = "unverified"
        association = "insufficient post-rollback comparison"
    elif not any(degraded(r) for r in prior):
        recovery = "unverified"
        association = "no preceding degradation established"
    else:
        recovery = "quiet samples observed"
        association = "temporally consistent with recovery"
    return {
        "recovery": recovery,
        "association": association,
        "marker": marker.ref,
        "before": len(before),
        "post": len(post),
        "degraded": [r.ref for r in bad],
        "version_mismatch": len(active),
        "baseline_ms": base,
        "post_refs": [r.ref for r in post],
    }


def continuity(before: list[Sample], during: list[Sample]) -> bool:
    """Retain a conservative cadence bound from the healthy period."""
    stamps = sorted({r.at for r in before})
    if len(stamps) < 3:
        return False
    period = median(b - a for a, b in itertools.pairwise(stamps))
    current = sorted({r.at for r in during})
    return len(current) >= 4 and all(b - a <= 1.85 * period for a, b in itertools.pairwise(current))


# Only measurement families which were actually observed in the healthy window
# can establish that a channel subsequently disappeared.
CHANNELS = {
    "pool": {"pool_pct", "acquire"},
    "query": {"query", "locks"},
    "queue": {"queue", "queued_ms"},
    "cache": {"hits", "misses"},
    "workers": {"workers_pct"},
    "transport": {"transport", "available"},
}


def missing_channels(before: list[Sample], during: list[Sample]) -> list[str]:
    return [
        name
        for name, fields in CHANNELS.items()
        if sum(bool(fields.intersection(row.metrics)) for row in before) >= 2
        and not any(fields.intersection(row.metrics) for row in during)
    ]


def investigate(window: Window) -> Row:
    start = perf_counter()
    result = frozen(window)
    result["version"] = "rules-v3.1"
    rows = window.visible()
    index = {r.ref: r for r in rows}
    removed = set()
    for series in result["series"]:
        key = series["service"], series["operation"]
        before = [
            r for r in rows if (r.service, r.operation) == key and not r.change and r.at < window.onset
        ]
        during = [
            r for r in rows if (r.service, r.operation) == key and not r.change and r.at >= window.onset
        ]
        markers = [r for r in rows if r.service == key[0] and r.change]
        change = rollback_assessment(before, during, markers)
        series["rollback_review"] = change
        series["missing"] = []
        if not continuity(before, during):
            series["missing"].append("Continuous request samples")
        if not any(r.metrics for r in during):
            series["missing"].append("Local resource measurements")
        if not markers and series["change"]["changed"]:
            series["missing"].append("Version change history")
        channels = missing_channels(before, during)
        series["missing"].extend(name + " measurements" for name in channels)
        for candidate in result["candidates"]:
            if (candidate["service"], candidate["operation"]) != key:
                continue
            reason = None
            if candidate["kind"] == "latency" and channels:
                reason = (
                    "Local slowdown observed; previously present "
                    + ", ".join(channels)
                    + " measurements are unavailable"
                )
            if candidate["kind"] == "intermittent" and not continuity(before, during):
                reason = "Intermittent attribution requires continuity relative to baseline cadence"
            if (
                candidate["kind"] in ("release", "configuration")
                and change["recovery"] == "persistent degradation"
            ):
                reason = "Deployment remains plausible; persistent degradation requires alternative mechanism and state checks"
            if reason:
                candidate["eligible"] = False
                candidate["decision"] = reason
                if candidate["id"] in result["chosen"]:
                    removed.add(candidate["id"])
    if removed:
        retained = [
            c for c in result["candidates"] if c["id"] in result["chosen"] and c["id"] not in removed
        ]
        explained = {ref for c in retained for ref in c.get("explained", [])}
        lost = {ref for c in result["candidates"] if c["id"] in removed for ref in c.get("explained", [])}
        residual = (set(result["residual"]) | lost) - explained
        groups: dict[tuple[str, str], list[str]] = defaultdict(list)
        for ref in sorted(residual):
            row = index[ref]
            groups[row.service, row.operation].append(ref)
        result.update(
            roots=[[c["service"], c["kind"]] for c in retained],
            chosen=[c["id"] for c in retained],
            claims=[c for c in result["claims"] if c["candidate"] not in removed],
            links=[edge for edge in result["links"] if edge[2] not in removed],
            residual=sorted(residual),
            unresolved=[refs for refs in groups.values() if len(refs) >= 2],
            affected=sorted({index[ref].service for ref in explained}),
            state="partial" if retained else "insufficient",
            support=min(result["support"], max(0, min((c["score"] for c in retained), default=0) - 2)),
            request="Gather continuous request samples and verify resource and dependency health",
        )
    result["eligible"] = sum(bool(c["eligible"]) for c in result["candidates"])
    if any(s["rollback_review"]["recovery"] == "persistent degradation" for s in result["series"]):
        result["request"] = (
            "Check current versions, resource health, persistent state and dependencies before confirming recovery"
        )
    result["ms"] = (perf_counter() - start) * 1000
    return result
