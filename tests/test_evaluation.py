from copy import deepcopy

import pytest
from traceweld.evaluation.fixtures import MANIFEST, ordinary, schedule, task_id
from traceweld.evaluation.run import evaluate, integrity, observable, quarantine, rate, score, structural
from traceweld.offline.core import import_data

from traceweld.research.contracts import encode, opaque
from traceweld.workbench.contracts import Capture
from traceweld.workbench.simulator import simulate
from traceweld.workbench.verify import analyze


def test_panel():
    result = evaluate()
    assert result["passed"] and result["screened"] == 256 and not result["quarantine"]
    assert len(result["cases"]) == 58
    for mode in ("deterministic", "combined", "learned"):
        metrics = result["metrics"][mode]
        assert metrics["positive_exact"]["numerator"] == 6
        assert metrics["correct_withholding"]["numerator"] == 8
        assert metrics["exact"]["groups"] == 13
        assert metrics["coverage"]["denominator"] == 14
        assert metrics["selective_error"]["numerator"] == 0
    for s in MANIFEST["cases"]:
        assert len({r["snapshot"] for r in result["cases"] if r["id"] == s["id"]}) == 1
    assert len({r["snapshot"] for r in result["cases"] if r["id"].startswith("pair-")}) == 1
    assert rate([], "passed")["rate"] is None and rate([], "passed")["group_wilson95"] is None


@pytest.mark.parametrize("key", ["structure", "exact", "group"])
def test_quarantine(key):
    a = {"id": "x", "exact": "a", "structure": "b", "group": "c", "split": "known"}
    b = {"id": "y", "exact": "d", "structure": "e", "group": "f", "split": "challenge"}
    assert not quarantine([a, b])
    b[key] = a[key]
    assert len(quarantine([a, b])) == 2
    assert structural(simulate(1, "query")) == structural(simulate(9, "query"))


def test_fabrication_fails():
    c = schedule([list("ddd")])
    r = analyze(c)
    assert integrity(c, r)
    claim = r.accepted[0]
    for key in ("witnesses", "support", "contrary"):
        bad = claim.evidence.model_copy(update={key: ("a" * 24,)})
        fake = r.model_copy(update={"accepted": (claim.model_copy(update={"evidence": bad}),)})
        assert not integrity(c, fake)
        assert not score(MANIFEST["cases"][3], c, fake)["passed"]
    spec = MANIFEST["traces"][0]
    b = import_data(encode(ordinary(spec)))
    assert not observable(spec, b.model_copy(update={"report": r}))


def test_invariants():
    c = schedule([list("jj--qq")])
    r = analyze(c)
    assert len(r.accepted) == 2
    for delta in (0, 5000):
        w = c.window
        rows = [
            s.model_copy(
                update={
                    "at": s.at + delta,
                    "seen": s.seen + delta,
                    "received": s.received + delta,
                    "trace": opaque(s.trace),
                }
            )
            for s in reversed(w.records)
        ]
        moved = Capture(
            window=w.model_copy(
                update={
                    "start": w.start + delta,
                    "onset": w.onset + delta,
                    "cutoff": w.cutoff + delta,
                    "records": tuple(rows),
                }
            ),
            ends=c.ends,
            receipts=c.receipts,
        )
        report = analyze(moved)
        assert report.accepted == r.accepted and report.features == r.features
        assert structural(moved) == structural(c)
        for old, new in zip(r.episodes, report.episodes, strict=True):
            assert new.onset == tuple(t + delta for t in old.onset)


def test_deletion_and_repair():
    c = schedule([list("qq")])
    ref = task_id(0, 1)
    assert analyze(c).accepted
    # Removing a required observation is either outside the contract or withholding.
    with pytest.raises(ValueError):
        Capture(window=c.window, ends=c.ends, receipts={k: v for k, v in c.receipts.items() if k != ref})
    missing = deepcopy(c)
    missing.receipts[ref] = missing.receipts[ref].model_copy(update={"query": None})
    assert not analyze(missing).accepted
    assert not analyze(schedule([list("q")])).accepted
    conflicting = schedule([list("qq")], "duplicate")
    assert not analyze(conflicting).accepted
    # Repairing the conflicting sequence can legitimately restore a claim.
    conflicting.receipts[task_id(0, 0)] = c.receipts[task_id(0, 0)]
    assert analyze(conflicting).accepted


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_elapsed_boundary(delta):
    # Hold phase excess at 150, vary self time around baseline without adding unknown time.
    c = schedule([[(150, 0)] * 2])
    rows = []
    for s in c.window.records:
        change = delta if 2700 <= s.at < 4500 else 0
        if change:
            s = s.model_copy(
                update={"ms": s.ms + change, "seen": s.seen + change, "received": s.received + change}
            )
            if s.service == "gateway":
                s = s.model_copy(update={"wait": s.wait + change})
                receipt = c.receipts[s.ref]
                c.receipts[s.ref] = receipt.model_copy(
                    update={"wait": receipt.wait.model_copy(update={"end": receipt.wait.end + change})}
                )
        rows.append(s)
    r = analyze(c.model_copy(update={"window": c.window.model_copy(update={"records": tuple(rows)})}))
    assert len(r.features) == 5
    assert (
        len(r.unresolved[0].evidence.witnesses) if r.unresolved else len(r.accepted[0].evidence.witnesses)
    ) == (0 if delta < 0 else 2)
    if delta > 0:
        assert "UNMEASURED_CONFOUNDER" in r.abstention.codes


@pytest.mark.parametrize("value", [149, 150, 151])
def test_absolute_symptom_threshold(value):
    c = schedule([[(value - 36, 0)] * 2])
    assert bool(analyze(c).episodes) == (value >= 150)


def test_false_measurement_fails_even_with_existing_refs():
    c = schedule([list("qq")])
    r = analyze(c)
    r.features[0].excess["query"] += 1
    assert not integrity(c, r)
    spec = MANIFEST["traces"][0]
    b = import_data(encode(ordinary(spec)))
    bars = b.timing.waterfall
    altered = (*bars[:-1], bars[-1].model_copy(update={"ref": "f" * 24}))
    fake = b.model_copy(update={"timing": b.timing.model_copy(update={"waterfall": altered})})
    assert not observable(spec, fake)
