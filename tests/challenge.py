"""Exposed schedule generator, blinded predictions and detached scoring."""

import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from traceweld.evaluation.fixtures import MANIFEST, schedule
from traceweld.evaluation.run import integrity, structural
from traceweld.offline.core import select
from traceweld.offline.io import parse, publish, read

from traceweld.research.contracts import digest, encode, opaque
from traceweld.workbench.contracts import Capture, Report
from traceweld.workbench.simulator import ROWS, simulate

MODES = ("deterministic", "learned", "combined")
SPEC = Path(__file__).with_name("interventions.json")


def task(path, i):
    return opaque("child", path, i)


def op(path):
    return f"node-{path} / route-{path}"


def build(paths, fault=""):
    rows = []
    notes = {}
    counts = Counter()
    for i in range(-4, max(map(len, paths))):
        for p, path in enumerate(paths):
            if i >= len(path):
                continue
            mark = path[i] if i >= 0 else "."
            start = 5000 + i * 1100 + 7 * p
            root, child = opaque("outer", p, i), task(p, i)
            resource = opaque("pool-v2", p)
            query = 11 + 201 * (mark == "q")
            journal = 6 + 171 * (mark == "j")
            retry = mark == "r"
            prefix = 3 + (193 if retry else 0)
            elapsed = prefix + query + journal + 2 + 197 * (mark == "u")
            for svc, ref, span, dur in [
                ("gateway", root, start, elapsed + 10),
                (f"node-{p}", child, start + 5, elapsed),
            ]:
                counts[svc] += 1
                is_child = ref == child
                data = {
                    "service": svc,
                    "operation": f"route-{p}",
                    "ref": ref,
                    "trace": opaque("request", p, i),
                    "at": span,
                    "seen": span + dur,
                    "received": span + dur + 1,
                    "ms": dur,
                    "error": False,
                    "async_work": False,
                }
                note = {
                    "producer": counts[svc],
                    "consumer": counts[svc],
                    "lost": 0,
                    "resource": resource,
                    "cpu_pct": 31,
                    "slot": "task" if is_child else "ingress",
                    "join": "serial",
                }
                if is_child:
                    data.update(
                        parent=root,
                        metrics={"query": query, "retries": int(retry), "queue_wait": 0, "cpu_pct": 31},
                    )
                    attempts = [{"number": 1, "lookup": {"start": 0, "end": 3}, "result": "ok"}]
                    if retry:
                        attempts[0].update(result="temporary", backoff={"start": 3, "end": 193})
                        attempts.append(
                            {"number": 2, "lookup": {"start": 193, "end": 196}, "result": "ok"}
                        )
                    barrier = opaque("done", p, i)
                    note.update(
                        wait={"start": 0, "end": 0},
                        attempts=attempts,
                        barrier=barrier,
                        committed=barrier,
                        query={"start": prefix, "end": prefix + query},
                        flush={"start": prefix + query, "end": prefix + query + journal},
                    )
                    if p == i == 0:
                        if fault == "loss":
                            note["lost"] = 1
                        if fault == "timer":
                            note["query"] = None
                        if fault == "skew":
                            data["seen"] = span - 1
                        if fault == "late":
                            data["received"] = 30001
                else:
                    data.update(wait=elapsed)
                    note.update(wait={"start": 5, "end": elapsed + 5}, waits_for=child)
                rows.append(data)
                notes[ref] = note
    return {
        "source": "checkout-b1",
        "window": {
            "start": 0,
            "onset": 4900,
            "cutoff": 30000,
            "records": sorted(rows, key=lambda r: (r["at"], r["ref"])),
        },
        "receipts": notes,
        "ends": counts,
    }


def familiar():
    for f in (*range(10), 21):
        for row in ROWS:
            yield simulate(f, row)
    for x in MANIFEST["cases"]:
        yield schedule([list(p) for p in x["lanes"]], x.get("fault", ""))


def fingerprint(c):
    return [digest(c), structural(c)]


def captures(folder):
    result = {}
    for p in sorted(folder.glob("*.json")):
        raw = read(p)
        parse(raw)
        result[p.stem] = Capture.model_validate_json(raw)
    if not result:
        raise ValueError("No inputs")
    return result


def predict(inputs):
    rows = {}
    for key, c in inputs.items():
        start = perf_counter_ns()
        alarm = any(s.ms >= 150 and c.receipts[s.ref].slot == "ingress" for s in c.window.records)
        rows[key] = {"snapshot": digest(c), "alarm": alarm, "alarm_ns": 0}
        rows[key]["alarm_ns"] = perf_counter_ns() - start
        for m in MODES:
            start = perf_counter_ns()
            r, _ = select(c, m)
            rows[key][m] = [perf_counter_ns() - start, r.model_dump(mode="json")]
    return rows


def score(inputs, rows, labels):
    assert inputs.keys() == rows.keys() == labels.keys()
    out = {}
    for m in MODES:
        cases = []
        for k, c in inputs.items():
            assert rows[k]["snapshot"] == digest(c)
            elapsed, raw = rows[k][m]
            r = Report.model_validate_json(encode(raw))
            ep = {e.key: sorted(e.members) for e in r.episodes}
            actual = sorted([p.operation, ep[p.episode], p.mechanism] for p in r.accepted)
            target = labels[k]
            expected = sorted(target["claims"])
            reason = target["reason"]
            codes = list(r.abstention.codes) if r.abstention else []
            ok = integrity(c, r)
            alarm = rows[k]["alarm"] == target["delay"]
            exact = actual == expected and (reason in codes if reason else not codes)
            cases.append(
                {
                    "id": k,
                    "actual": actual,
                    "expected": expected,
                    "exact": exact,
                    "codes": codes,
                    "integrity": ok,
                    "alarm": alarm,
                    "proposals": len(r.proposals),
                    "ns": elapsed,
                    "passed": ok and exact and alarm,
                }
            )
        pos = [x for x in cases if x["expected"]]
        neg = [x for x in cases if not x["expected"]]
        claims = [x for x in cases if x["actual"]]

        def ratio(n, group):
            return [n, len(group), n / len(group) if group else None]

        out[m] = {
            "cases": cases,
            "proposals": sum(x["proposals"] for x in cases),
            "exact": ratio(sum(x["exact"] for x in cases), cases),
            "integrity": ratio(sum(x["integrity"] for x in cases), cases),
            "missed": ratio(sum(any(y not in x["actual"] for y in x["expected"]) for x in pos), pos),
            "coverage": ratio(len(claims), cases),
            "alarm": ratio(sum(x["alarm"] for x in cases), cases),
            "selective_error": ratio(sum(not x["passed"] for x in claims), claims),
            "false_claim": ratio(sum(bool(x["actual"]) for x in neg), neg),
            "withheld": ratio(sum(x["exact"] for x in neg), neg),
        }
    return out


def panel(dest):
    dest.mkdir()
    known = {x for c in familiar() for x in fingerprint(c)}
    seen = {}
    inputs = {}
    labels = {}
    screening = {}
    for key, paths, fault, truth, reason in json.loads(SPEC.read_text()):
        group = ["interleaved-v2", len(paths), paths, fault]
        try:
            c = Capture.model_validate_json(encode(build(paths, fault)))
        except ValueError as e:
            screening[key] = {
                "rejected": True,
                "passed": reason == "reject",
                "group": group,
                "error": str(e)[:250],
            }
            continue
        pair = fingerprint(c)
        collision = any(
            x in known or (x in seen and not (seen[x] == "scheduler" and key == "lock")) for x in pair
        )
        screening[key] = {
            "fingerprint": pair,
            "quarantined": collision,
            "passed": not collision and reason != "reject",
            "group": group,
        }
        if collision:
            continue
        for x in pair:
            seen[x] = key
        inputs[key] = c
        labels[key] = {
            "claims": [[op(p), sorted(task(p, i) for i in ids), kind] for p, ids, kind in truth],
            "reason": reason,
            "delay": any(set(path) - {"."} for path in paths),
        }
    publish(dest / "screen.json", encode(screening))
    predictions = predict(inputs)
    publish(dest / "predictions.json", encode(predictions))
    scores = score(inputs, predictions, labels)
    publish(dest / "scores.json", encode(scores))
    for k, v in scores.items():
        print(k, {a: b for a, b in v.items() if a != "cases"})
    assert all(x["passed"] for x in screening.values()) and all(
        x["passed"] for v in scores.values() for x in v["cases"]
    )


if __name__ == "__main__":
    action, *args = sys.argv[1:]
    if action == "schema":
        print(json.dumps(Capture.model_json_schema()))
    elif action == "run":
        panel(Path(args[0]))
    elif action == "blind":
        inputs = captures(Path(args[0]))
        known = {x for c in familiar() for x in fingerprint(c)}
        for _, paths, fault, _, reason in json.loads(SPEC.read_text()):
            if reason != "reject":
                known.update(fingerprint(Capture.model_validate_json(encode(build(paths, fault)))))
        for c in inputs.values():
            pair = fingerprint(c)
            if known.intersection(pair):
                raise ValueError("Structural overlap. Quarantine before evaluation.")
            known.update(pair)
        raw = encode(predict(inputs))
        publish(Path(args[1]), raw)
        print(sha256(raw).hexdigest())
    elif action == "score":
        raw = read(Path(args[1]), 4 << 20)
        if sha256(raw).hexdigest() != args[2]:
            raise ValueError("Prediction drift")
        print(json.dumps(score(captures(Path(args[0])), parse(raw, 4 << 20), parse(read(Path(args[3]))))))
    else:
        raise ValueError("Unknown command")
