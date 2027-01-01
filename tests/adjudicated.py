"""Replay the exposed v2 failure and score the same predictions under v3."""

import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

from challenge import MODES, SPEC
from traceweld.offline.io import publish

from traceweld.research.contracts import digest, encode


def evaluate(dest):
    if not __debug__:
        raise RuntimeError("Qualification requires assertions")
    config = json.loads((SPEC.parent / "fixtures/challenge-v3.json").read_text())
    frozen = config["v2"]
    scorer = SPEC.with_name("challenge.py")
    assert sha256(SPEC.read_bytes()).hexdigest() == frozen["spec"]
    assert sha256(scorer.read_bytes()).hexdigest() == frozen["scorer"]
    dest.mkdir()
    prior = dest / "v2"
    run = subprocess.run(
        [sys.executable, str(scorer), "run", str(prior)],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    publish(dest / "v2.log", run.stdout)
    # A nonzero status alone is never evidence of the known failure.
    assert run.returncode == 1 and run.stdout.rstrip().endswith(b"AssertionError")
    screen = json.loads((prior / "screen.json").read_bytes())
    predictions = json.loads((prior / "predictions.json").read_bytes())
    results = json.loads((prior / "scores.json").read_bytes())
    assert digest(screen) == frozen["screen"] and all(item["passed"] for item in screen.values())
    assert {k for k, v in screen.items() if v.get("rejected")} == {"clock", "arrival"}
    for row in predictions.values():
        del row["alarm_ns"]
        for mode in MODES:
            row[mode] = row[mode][1]
    assert digest(predictions) == frozen["predictions_without_timings"]
    for result in results.values():
        for case in result["cases"]:
            del case["ns"]
    assert digest(results) == frozen["scores_without_timings"]
    # Count trailing nominal requests from the intervention schedule alone.
    minimum = config["minimum_recovery_per_affected_path"]
    assert minimum == 2
    insufficient = {}
    for key, paths, _, truth, _ in json.loads(SPEC.read_text()):
        tails = {str(p): len(paths[p]) - len(paths[p].rstrip(".")) for p, _, _ in truth}
        if any(n < minimum for n in tails.values()):
            insufficient[key] = tails
    assert (
        insufficient
        == {k: v["nominal_tail"] for k, v in config["insufficient"].items()}
        == {"branches": {"0": 3, "1": 1}}
    )
    report = {"version": config["version"], "scope": config["scope"], "modes": {}}
    for mode in MODES:
        original = results[mode]
        cases = original["cases"]
        assert original["exact"][:2] == [9, 10]
        assert [x["id"] for x in cases if not x["passed"]] == ["branches"]
        decisions = []
        for case in cases:
            key = case["id"]
            rule = config["insufficient"].get(key)
            valid = case["exact"]
            if rule:
                assert rule["decision"] == [] and "EPISODE_BOUNDARY_UNCERTAIN" in rule["codes"]
                expected_codes = sorted(rule["codes"] + rule["additional_codes"][mode])
                valid = case["actual"] == rule["decision"] and case["codes"] == expected_codes
            decisions.append(
                {
                    "id": key,
                    "incident_target": case["expected"],
                    "decision_target": rule["decision"] if rule else case["expected"],
                    "actual": case["actual"],
                    "codes": case["codes"],
                    "passed": valid and case["alarm"] and case["integrity"],
                }
            )
        positives = [x for x in cases if x["expected"]]
        eligible = [x for x in positives if x["id"] not in insufficient]

        def matched(items):
            return [sum(x["exact"] for x in items), len(items)]

        metrics = {
            "v2_exact": original["exact"][:2],
            "incident_sensitivity": matched(positives),
            "eligible_positive": matched(eligible),
            "evidence_decisions": [sum(x["passed"] for x in decisions), len(decisions)],
            "controls": original["withheld"][:2],
            "alarm": original["alarm"][:2],
        }
        print(mode, metrics)
        report["modes"][mode] = {"metrics": metrics, "cases": decisions}
    publish(dest / "v3.json", encode(report))
    assert all(x["passed"] for mode in report["modes"].values() for x in mode["cases"])


if __name__ == "__main__":
    evaluate(Path(sys.argv[1]))
