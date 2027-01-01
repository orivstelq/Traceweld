import pytest
from traceweld.offline.core import select

from traceweld.workbench.contracts import Capture
from traceweld.workbench.measure import measure, segment
from traceweld.workbench.simulator import simulate
from traceweld.workbench.verify import analyze, rank, verify


def edited(c, rows):
    return Capture(
        window=c.window.model_copy(update={"records": tuple(rows)}), receipts=c.receipts, ends=c.ends
    )


@pytest.mark.parametrize("value", [99, 100, 101, 149, 150, 151])
def test_phase_boundaries(value):
    c = simulate(0, "query")
    a = measure(c)
    segment(a, c)
    for f in a.features:
        if f.symptom:
            f.excess["query"] = value
    assert bool(rank(a)) == (value >= 100)
    # The verifier recomputes these features. Isolate exact excess from elapsed.
    from traceweld.evaluation.fixtures import schedule

    snapshot = schedule([[(value, 0)] * 2])
    r = analyze(snapshot)
    assert bool(r.accepted) == (value >= 150)
    if value >= 150:
        assert "MISSING_PROPOSAL" in verify(snapshot, ()).abstention.codes


@pytest.mark.parametrize("other", [9, 10, 11])
def test_competing(other):
    from traceweld.evaluation.fixtures import schedule

    r = analyze(schedule([[(180, other)] * 2]))
    assert bool(r.accepted) == (other <= 10)


def test_refs_and_witnesses():
    c = simulate(0, "query")
    p = analyze(c).proposals[0]
    for refs in ((p.refs[0],) * 2, ("a" * 24,), (c.window.records[0].ref,)):
        with pytest.raises(ValueError):
            verify(c, (p.model_copy(update={"refs": refs}),))
    with pytest.raises(ValueError):
        verify(c, (p, p))
    assert not verify(c, (p.model_copy(update={"refs": p.refs[:1]}),)).accepted
    traces = {s.trace for s in c.window.records if s.ref in p.refs}
    same = edited(
        c,
        [s.model_copy(update={"trace": "a" * 24}) if s.trace in traces else s for s in c.window.records],
    )
    assert "AMBIGUOUS_MECHANISM" in analyze(same).abstention.codes


def test_cutoff_and_stream():
    c = simulate(0, "holder")
    s = c.window.records[-1]
    for delta in [-1, 0, 1]:
        rows = (*c.window.records[:-1], s.model_copy(update={"received": c.window.cutoff + delta}))
        if delta > 0:
            with pytest.raises(ValueError):
                edited(c, rows)
        else:
            assert analyze(edited(c, rows)).accepted
    for change in ("lease", "stream"):
        ref = next(k for k, r in c.receipts.items() if r.lease)
        r = c.receipts[ref]
        if change == "lease":
            c2 = c.model_copy(
                update={
                    "receipts": {
                        **c.receipts,
                        ref: r.model_copy(
                            update={"lease": r.lease.model_copy(update={"end": r.lease.end - 1})}
                        ),
                    }
                }
            )
        else:
            c2 = c.model_copy(update={"ends": {**c.ends, "gateway": 100}})
        report = analyze(c2)
        assert not report.complete and not report.accepted


def test_global_and_overlap():
    r = analyze(simulate(0, "parallel"))
    assert {p.mechanism for p in r.accepted} == {"query", "journal"}
    assert r.episodes[0].relation == "overlap"
    assert any(d.overlap_ms > 150 and d.measured_ms < d.elapsed_ms for d in r.features)
    for row in (
        "missing",
        "gap",
        "conflict",
        "late",
        "orphan",
        "consumer",
        "confounded",
        "detached",
        "unknown",
    ):
        r = analyze(simulate(0, row))
        assert not r.accepted and r.abstention
    r = analyze(simulate(0, "normal"))
    assert r.complete and not r.accepted and r.abstention.codes == ("NO_MATERIAL_SYMPTOM",)
    for row in ("gap", "conflict"):
        r, selection = select(simulate(21, row), "learned")
        assert "MISSING_PROPOSAL" in r.abstention.codes
        assert selection.filtered_out and not selection.upstream_absent
