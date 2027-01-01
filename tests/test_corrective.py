"""Paired development controls for owner citations and recovery evidence."""

import pytest
from challenge import MODES, build, op, task
from pydantic import ValidationError
from traceweld.evaluation.run import integrity
from traceweld.offline.core import select

from traceweld.research.contracts import encode, opaque
from traceweld.workbench.contracts import Capture
from traceweld.workbench.simulator import simulate


def capture(data):
    return Capture.model_validate_json(encode(data))


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("case", ["holder", "orphan", "partial", "short_lease"])
def test_owner_provenance(case, mode):
    c = simulate(2, "orphan" if case == "orphan" else "holder")
    refs = {t: rc.holder for t, rc in c.receipts.items() if rc.holder}
    assert len(refs) == 4
    t, owner = next(iter(refs.items()))
    raw = c.model_dump(mode="json")
    if case == "partial":
        raw["receipts"][t]["holder"] = opaque("absent")
    if case == "short_lease":
        raw["receipts"][owner]["lease"]["end"] -= 1
    c = capture(raw)
    r, _ = select(c, mode)
    assert integrity(c, r)
    if case == "holder":
        assert [p.mechanism for p in r.accepted] == ["holder"]
    else:
        assert not r.accepted and not r.complete
        expected = "CONFLICTING_EVIDENCE" if case == "short_lease" else "MISSING_TELEMETRY"
        assert expected in r.abstention.codes and r.abstention.next_measurement
    if mode != "learned" or case == "holder":
        assert r.accepted or r.unresolved
    for claim in (*r.accepted, *r.unresolved):
        b = claim.evidence
        assert set(b.support) <= c.receipts.keys()
        for ref in refs:
            holder = c.receipts[ref].holder
            if holder in c.receipts:
                assert b.support.count(holder) == 1
                assert b.support.index(holder) == b.support.index(ref) + 2
            else:
                assert holder not in b.support and "MISSING_TELEMETRY" in b.missing


@pytest.mark.parametrize("recoveries", [0, 1, 2, 3])
@pytest.mark.parametrize("pattern", ["journal", "branches", "competing"])
@pytest.mark.parametrize("mode", MODES)
def test_recovery_path_boundary(recoveries, pattern, mode):
    tail = "." * recoveries
    paths = {
        "branches": ["qq...", "..jj" + tail, ".....", "....."],
        "journal": ["..jj" + tail],
        "competing": ["qjqj" + tail],
    }[pattern]
    c = capture(build(paths))
    r, _ = select(c, mode)
    assert integrity(c, r)
    path = int(pattern == "branches")
    episodes = {e.operation: e for e in r.episodes}
    target = episodes[op(path)]
    assert (target.recovery is not None) == (recoveries >= 2)
    if path:
        assert episodes[op(0)].recovery is not None
    if recoveries < 2:
        assert not r.accepted and "EPISODE_BOUNDARY_UNCERTAIN" in r.abstention.codes
        return
    expected = {(op(path), "journal")}
    if pattern != "journal":
        expected.add((op(0), "query"))
    assert {(p.operation, p.mechanism) for p in r.accepted} == expected
    assert not r.abstention


@pytest.mark.parametrize("arrival", ["cutoff", "late", "missing"])
@pytest.mark.parametrize("ordinal", [1, 2, 3])
def test_recovery_receipt_admission(arrival, ordinal):
    data = build(["qq...", "..jj..."])
    ref = task(1, 3 + ordinal)
    s = next(row for row in data["window"]["records"] if row["ref"] == ref)
    s["received"] = data["window"]["cutoff"] + int(arrival == "late")
    if arrival == "missing":
        del data["receipts"][ref]
    if arrival != "cutoff":
        with pytest.raises(ValidationError, match="Incomplete snapshot"):
            capture(data)
        return
    c = capture(data)
    for m in MODES:
        r, _ = select(c, m)
        assert integrity(c, r) and {p.mechanism for p in r.accepted} == {"query", "journal"}


@pytest.mark.parametrize("recoveries", [0, 1, 2, 3])
@pytest.mark.parametrize("mode", MODES)
def test_recovery_does_not_resolve_competing_mechanisms(recoveries, mode):
    data = build(["qq" + "." * recoveries])
    # Both phases are slow on the same two requests. Neither has a unique witness.
    for row in data["window"]["records"]:
        if row["at"] < 4900 or row["ms"] < 150:
            continue
        rc = data["receipts"][row["ref"]]
        for k in ("ms", "seen", "received"):
            row[k] += 171
        if rc["slot"] == "ingress":
            row["wait"] += 171
            rc["wait"]["end"] += 171
        else:
            rc["flush"]["end"] += 171
    c = capture(data)
    r, _ = select(c, mode)
    assert integrity(c, r) and not r.accepted
    codes = r.abstention.codes
    assert ("EPISODE_BOUNDARY_UNCERTAIN" in codes) == (recoveries < 2)
    assert "AMBIGUOUS_MECHANISM" in codes
    assert "UNEXPLAINED_SYMPTOMS" in codes
