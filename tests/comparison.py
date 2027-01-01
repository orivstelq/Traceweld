"""Keep per-window differences, including overlaps and full provenance."""

import json
import sys
from collections import Counter
from pathlib import Path

from traceweld.evaluation.run import integrity
from traceweld.offline.core import select
from traceweld.offline.io import publish

from traceweld.research.contracts import digest, encode
from traceweld.workbench.api import FIT, render, replay
from traceweld.workbench.measure import measure, segment
from traceweld.workbench.ranking import order
from traceweld.workbench.simulator import ROWS, simulate


def compare(folder):
    folder.mkdir()
    counts = Counter()
    for family in range(10):
        for pattern in ROWS:
            c = simulate(family, pattern)
            a = measure(c)
            segment(a, c)
            index = {s.ref: s.trace for s in c.window.records}
            modes = {}
            for mode in ("deterministic", "learned", "combined"):
                x = replay(c, mode)
                r = x.report
                result, selection = select(c, mode)
                assert r == result
                valid = integrity(c, r)
                dangling = sorted(
                    {t for u in r.unresolved for t in u.evidence.support if t not in c.receipts}
                )
                if not valid:
                    counts["invalid_bindings"] += 1
                    assert (
                        not r.accepted
                        and any(dangling)
                        and pattern == "orphan"
                        and "MISSING_TELEMETRY" in r.abstention.codes
                    )
                keys = [(p.episode, p.mechanism) for p in r.proposals]
                modes[mode] = {
                    "integrity": valid,
                    "dangling": dangling,
                    "ordered": r.proposals,
                    "membership": sorted((p.episode, p.mechanism, sorted(p.refs)) for p in r.proposals),
                    "duplicate": len(keys) != len(set(keys)),
                    "accepted": r.accepted,
                    "abstention": r.abstention,
                    "unresolved": r.unresolved,
                    "selection": selection,
                    "contrary": r.contradictions,
                    "complete": r.complete,
                    "snapshot": r.snapshot,
                    "witnesses": [[index[t] for t in p.evidence.witnesses] for p in r.accepted],
                    "episodes": r.episodes,
                    "features": digest(r.model_dump(mode="json")["features"]),
                    "report": digest(r),
                }
            values = list(modes.values())
            diffs = [k for k in values[0] if any(m[k] != values[0][k] for m in values[1:])]
            counts.update(diffs)
            scores = order(a, x.rules, FIT)[2]
            flags = {
                "tie": len(set(scores)) < len(scores),
                "duplicate_keys": any(m["duplicate"] for m in values),
                "filtered": bool(modes["learned"]["selection"].filtered_out),
                "absent": bool(selection.upstream_absent),
                "reordered": any(
                    [p for p in x.rules if p in m["ordered"]] != list(m["ordered"]) for m in values
                ),
            }
            counts.update(k for k, v in flags.items() if v)
            out = {
                "family": family,
                "pattern": pattern,
                "producer": "simulator",
                "fit": digest(FIT),
                "scores": scores,
                "differences": diffs,
                "flags": flags,
                "modes": modes,
            }
            publish(folder / f"{family}-{pattern}.json", encode_serial(out))
    for i in range(18):
        for m in ("deterministic", "learned", "combined"):
            render(i, m)
    before = render.cache_info()
    for i in range(18):
        for m in ("deterministic", "learned", "combined"):
            render(i, m)
    assert render.cache_info().hits - before.hits == 54 and before.maxsize == before.currsize == 54
    print(counts)
    assert len(list(folder.glob("*.json"))) == 220
    assert (counts["ordered"], counts["abstention"], counts["accepted"]) == (86, 50, 0)
    publish(folder / "summary.json", encode(counts))
    if counts["invalid_bindings"]:
        raise ValueError("Unresolved references failed integrity. See orphan rows.")


def encode_serial(obj):
    return json.dumps(
        obj, default=lambda x: x.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    ).encode()


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
