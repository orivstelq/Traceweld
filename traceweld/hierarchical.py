"""Rules v3.3: distinguish confirmed mechanisms from measured operation degradation."""

from statistics import median

from .capabilities import Declarations
from .capabilities import investigate as conservative
from .research.contracts import Row
from .robustness.engine import intervals, verify_fact
from .robustness.schema import Window

VERSION = "rules-v3.3"


def latency_evidence(w: Window, service: str, operation: str, refs: list[str]) -> Row | None:
    """Verify independent, incident-only observations of unaccounted span duration.

    Exclusive duration can itself contain uninstrumented waiting. This predicate
    establishes operation degradation and makes no claim about its mechanism.
    """
    visible = w.visible()
    timings = intervals(visible)
    group = [r for r in visible if (r.service, r.operation) == (service, operation) and not r.change]
    before = [r for r in group if r.at < w.onset and timings[r.ref]["exclusive"] is not None]
    during = [r for r in group if r.at >= w.onset]
    direct = [r for r in during if r.ref in refs]
    if (
        len(refs) != len(set(refs))
        or not 2 <= len(refs) <= 4
        or len(direct) != len(refs)
        or len({r.trace for r in before if r.trace}) < 3
        or len({r.trace for r in direct if r.trace}) < 2
    ):
        return None
    baseline = median(timings[r.ref]["exclusive"] for r in before)
    threshold = max(150, 2 * baseline)
    if any(
        timings[r.ref]["exclusive"] is None
        or timings[r.ref]["exclusive"] < threshold
        or verify_fact("latency", r, during, before, []) != "verified"
        for r in direct
    ):
        return None
    return {
        "baseline_exclusive_ms": baseline,
        "incident_exclusive_ms": median(timings[r.ref]["exclusive"] for r in direct),
        "interval": [min(r.at for r in direct), max(r.at + r.ms for r in direct)],
        "independent_traces": len({r.trace for r in direct if r.trace}),
    }


def investigate(w: Window, declarations: Declarations | None = None) -> Row:
    """Keep v3.2 causal decisions and recover independently verified symptom findings."""
    result = conservative(w, declarations)
    result["version"] = VERSION
    candidates = {(c["service"], c["operation"], c["kind"]): c for c in result["candidates"]}
    confirmed = [c for c in result["candidates"] if c["id"] in result["chosen"]]
    occupied = {(c["service"], c["operation"]) for c in confirmed}
    localized = []
    for item in result["localization"]:
        key = item["service"], item["operation"]
        candidate = candidates.get((*key, "latency"))
        # Frozen v3 issued citations only for selected hypotheses. Retain its
        # bounded evidence selection, rather than promoting arbitrary candidates.
        if key in occupied or not candidate or candidate["contrary"] or not candidate.get("citations"):
            continue
        refs = candidate["citations"]
        proof = latency_evidence(w, *key, refs)
        if proof is None:
            continue
        occupied.add(key)
        localized.append(
            {
                "service": key[0],
                "operation": key[1],
                "symptom": "latency",
                "mechanism": None,
                "refs": refs,
                "missing": item["missing"],
                "evidence": proof,
                "rank": candidate["final"],
            }
        )
    result["localization"] = localized
    findings = [
        {
            "service": c["service"],
            "operation": c["operation"],
            "mechanism": c["kind"],
            "symptom": None,
            "refs": c["citations"],
            "rank": c["final"],
        }
        for c in confirmed
    ] + localized
    result["findings"] = sorted(findings, key=lambda finding: finding["rank"])
    # Preserve the historical state and causal evidence metrics. The additional
    # disposition describes the information available to an operator.
    if localized:
        result["disposition"] = (
            "partial diagnosis with unresolved operation degradation"
            if confirmed
            else "operation degradation observed; mechanism unresolved"
        )
    elif confirmed:
        result["disposition"] = (
            "partial diagnosis with missing or conflicting evidence"
            if result["state"] == "partial"
            else "service and mechanism supported"
        )
    else:
        result["disposition"] = {
            "ambiguous": "ambiguous attribution",
            "healthy": "no diagnosis required",
        }.get(result["state"], "insufficient evidence")
    return result
