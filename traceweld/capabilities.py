"""Rules v3.2 capability-aware attribution over the preserved v3.1 patch."""

from collections import defaultdict
from itertools import pairwise
from statistics import median
from typing import Literal

from .research.contracts import Row
from .robustness.engine import measurements
from .robustness.schema import Window
from .stabilization import CHANNELS
from .stabilization import investigate as prior

type Declaration = Literal["configured", "not instrumented", "unavailable"]
type Declarations = dict[tuple[str, str, str], Declaration]

# Each family must have the fields required to distinguish its mechanism.
FIELDS = {**CHANNELS, "workers": {"workers_pct", "completed"}}


def capability(
    window: Window, service: str, operation: str, channel: str, declarations: Declarations | None = None
) -> Row:
    rows = [
        r for r in window.visible() if r.service == service and r.operation == operation and not r.change
    ]
    fields = FIELDS[channel]
    observed = [r for r in rows if fields <= r.metrics.keys()]
    base = [r for r in observed if r.at < window.onset]
    incident = [r for r in observed if r.at >= window.onset]
    stamps = sorted({r.at for r in base})
    cadence = median(b - a for a, b in pairwise(stamps)) if len(stamps) >= 3 else None
    current = sorted({r.at for r in incident})
    missing = [[a, b] for a, b in pairwise(current) if cadence and b - a > 1.85 * cadence]
    declared = (declarations or {}).get((service, operation, channel))
    abnormal = any(channel in measurements(r) for r in incident)
    if len(base) >= 2 and not incident:
        state = "disappeared"
    elif not observed:
        state = declared or "unknown"
        if state == "configured":
            state = "unavailable"
    elif len(base) < 3 or len(incident) < 2:
        state = "insufficient samples"
    elif missing or cadence and current[-1] + 2 * cadence < max(r.at for r in rows):
        state = "stale"
    else:
        state = "abnormal" if abnormal else "observed healthy"
    return {
        "service": service,
        "operation": operation,
        "channel": channel,
        "measurement_type": "resource",
        "state": state,
        "declaration": declared,
        "source": "observation history"
        if observed
        else "instrumentation declaration"
        if declared
        else "unknown",
        "reliability": "observed" if observed else "declared" if declared else "unknown",
        "baseline": len(base),
        "incident": len(incident),
        "sample_count": len(observed),
        "cadence_ms": cadence,
        "last_observed": max((r.at for r in observed), default=None),
        "missing_intervals": missing,
    }


def investigate(window: Window, declarations: Declarations | None = None) -> Row:
    result = prior(window)
    result["version"] = "rules-v3.2"
    rows = {r.ref: r for r in window.visible()}
    removed: set[str] = set()
    localization = []
    for series in result["series"]:
        service, operation = series["service"], series["operation"]
        caps = [capability(window, service, operation, name, declarations) for name in FIELDS]
        series["capabilities"] = caps
        # Healthy CPU and throughput alone cannot distinguish processing delay
        # from an unmeasured queue, pool, worker, or network wait.
        # Every potentially competing resource family needs healthy observations.
        # A declaration of missing instrumentation never establishes health.
        relevant = [c for c in caps if c["channel"] in ("queue", "pool", "workers", "transport", "query")]
        adequate = all(c["state"] == "observed healthy" for c in relevant)
        for c in result["candidates"]:
            if (c["service"], c["operation"], c["kind"]) != (service, operation, "latency"):
                continue
            selected = c["id"] in result["chosen"]
            previously_missing = c["decision"].startswith("Local slowdown observed;")
            if not previously_missing and (not selected or adequate):
                continue
            c["eligible"] = False
            c["decision"] = "Local latency observed; underlying mechanism unresolved"
            if selected:
                removed.add(c["id"])
            localization.append(
                {
                    "service": service,
                    "operation": operation,
                    "symptom": "latency",
                    "refs": c["refs"],
                    "missing": [x["channel"] for x in relevant if x["state"] != "observed healthy"],
                }
            )
    if removed:
        kept = [c for c in result["candidates"] if c["id"] in result["chosen"] and c["id"] not in removed]
        explained = {ref for c in kept for ref in c["explained"]}
        lost = {ref for c in result["candidates"] if c["id"] in removed for ref in c["explained"]}
        residual = (set(result["residual"]) | lost) - explained
        groups: dict[tuple[str, str], list[str]] = defaultdict(list)
        for ref in sorted(residual):
            r = rows[ref]
            groups[r.service, r.operation].append(ref)
        result.update(
            roots=[[c["service"], c["kind"]] for c in kept],
            chosen=[c["id"] for c in kept],
            claims=[c for c in result["claims"] if c["candidate"] not in removed],
            links=[edge for edge in result["links"] if edge[2] not in removed],
            residual=sorted(residual),
            unresolved=[v for v in groups.values() if len(v) >= 2],
            affected=sorted({rows[r].service for r in explained}),
            state="partial" if kept else "insufficient",
            support=min(result["support"], max(0, min((c["score"] for c in kept), default=0) - 2)),
            request="Collect missing queue wait, pool acquisition, worker utilization, transport and query measurements at the localized operations.",
        )
    result["localization"] = localization
    result["eligible"] = sum(bool(c["eligible"]) for c in result["candidates"])
    return result
