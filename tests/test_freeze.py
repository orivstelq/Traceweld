"""Public v0.1.1 observations. The oracle is data, never refreshed by tests."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from traceweld.research.contracts import digest
from traceweld.workbench.api import REPLAYS, Replay, render, replay, router
from traceweld.workbench.simulator import ROWS, simulate

MODES = ("deterministic", "learned", "combined")
GOLDEN = Path(__file__).parent / "fixtures/replay-v1.json"


def semantics(result):
    report = result.report
    return {
        "ordered": [[p.episode, p.mechanism, list(p.refs)] for p in report.proposals],
        "set": sorted((p.episode, p.mechanism, sorted(p.refs)) for p in report.proposals),
        "accepted": [[p.episode, p.mechanism] for p in report.accepted],
        "codes": list(report.abstention.codes) if report.abstention else [],
        "complete": report.complete,
    }


def http():
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        root = "/api/engineering/replay/"
        for bad in ("-1", "18", "oops", "1?mode=invalid"):
            assert client.get(root + bad).status_code == 422
        out = {}
        for i, row in enumerate(REPLAYS):
            url = root + str(i)
            modes = {}
            for mode in MODES:
                render.cache_clear()
                r = client.get(url, params={"mode": mode})
                assert r.status_code == 200 and r.headers["content-type"] == "application/json"
                assert r.headers["cache-control"] == "no-store"
                result = Replay.model_validate_json(r.content)
                assert result.mode == mode and result == replay(simulate(21, row), mode)
                assert render.__wrapped__(i, mode) == r.content
                modes[mode] = {
                    "bytes": hashlib.sha256(r.content).hexdigest(),
                    "semantic": digest(result),
                    "claims": [p.mechanism for p in result.report.accepted],
                    "codes": semantics(result)["codes"],
                    "complete": result.report.complete,
                }
            for mode in MODES[::-1]:
                response = client.get(url, params={"mode": mode})
                assert digest(Replay.model_validate_json(response.content)) == modes[mode]["semantic"]
            assert client.get(url).content == render(i, "deterministic")
            out[row] = modes
    return out


def historical_digest(c, report, change):
    """Reverse only the enumerated absent-holder deletions on a detached copy."""
    assert digest(report) == change["after"]
    assert not report.complete and not report.accepted
    assert "MISSING_TELEMETRY" in report.abstention.codes
    assert len(report.unresolved) == 1
    missing = {rc.holder for rc in c.receipts.values() if rc.holder and rc.holder not in c.receipts}
    raw = report.model_dump(mode="json")
    support = raw["unresolved"][0]["evidence"]["support"]
    assert set(support) <= c.receipts.keys()
    assert [i for i, _ in change["removed"]] == [2, 13, 16, 19]
    assert {ref for _, ref in change["removed"]} == missing and len(missing) == 4
    for index, ref in change["removed"]:
        support.insert(index, ref)
    assert digest(raw) == change["before"]
    return digest(raw)


def matrix():
    delta = json.loads(GOLDEN.with_name("replay-v2.json").read_text())
    assert delta["version"] == "replay-v2" and delta["original"] == GOLDEN.name
    assert delta["path"] == "/unresolved/0/evidence/support"
    changes = delta["reports"]
    assert set(changes) == {f"{f}-orphan/{m}" for f in range(10) for m in ("deterministic", "combined")}
    matrix = []
    original = []
    totals = dict.fromkeys(("ordered", "set", "abstention", "accepted", "accepted_set"), 0)
    for family in range(10):
        for row in ROWS:
            c = simulate(family, row)
            results = [replay(c, m) for m in MODES]
            reports = [r.report for r in results]
            summary = [semantics(r) for r in results]
            values = {
                "ordered": [r.proposals for r in reports],
                "set": [s["set"] for s in summary],
                "accepted": [r.accepted for r in reports],
                "accepted_set": [sorted(s["accepted"]) for s in summary],
                "abstention": [r.abstention for r in reports],
            }
            for k, v in values.items():
                totals[k] += any(x != v[0] for x in v)
            current = [digest(r) for r in reports]
            matrix.append([family, row, summary, current])
            prior = current.copy()
            for i, mode in enumerate(MODES):
                key = f"{family}-{row}/{mode}"
                if key in changes:
                    prior[i] = historical_digest(c, reports[i], changes.pop(key))
            original.append([family, row, summary, prior])
    assert not changes and len(matrix) == 220
    assert digest(matrix) == delta["semantic"]
    assert {"differences": totals, "semantic": digest(original)} == json.loads(GOLDEN.read_text())[
        "matrix"
    ]
    return {"differences": totals, "semantic": digest(matrix)}


def test_matrix():
    assert hashlib.sha256(GOLDEN.read_bytes()).hexdigest() == (
        "4c0c1db5502a2b98eb449ca53ea993353471d1ec0bb7d348d394b550578ab299"
    )
    matrix()


def test_http_seeds():
    oracle = json.loads(GOLDEN.read_text())["http"]
    for seed in ("7", "219"):
        actual = json.loads(
            subprocess.check_output(
                [sys.executable, __file__],
                env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": str(GOLDEN.parents[2])},
            )
        )
        for row in oracle:
            for mode in MODES:
                got = actual[row][mode]
                expected = oracle[row][mode]
                assert got["semantic"] == expected["semantic"]
                assert got["bytes"] == expected["bytes"]
        assert actual == oracle


if __name__ == "__main__":
    print(json.dumps(http()))
