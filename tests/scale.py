"""Run serially with the candidate interpreter. No other benchmarks or builds."""

import json
import math
import os
import resource
import statistics
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path


def case(n, deep=False):
    spans = []
    for i in range(n):
        s = 10**18 + i
        spans.append(
            {
                "traceId": "1" * 32,
                "spanId": f"{i + 1:016x}",
                "name": f"op-{i % 9}",
                "startTimeUnixNano": str(s),
                "endTimeUnixNano": str(s + 2 * n - i * 2),
                "parentSpanId": f"{i if deep else 1:016x}" if i else "",
            }
        )
    return json.dumps(
        {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}, separators=(",", ":")
    ).encode()


def describe(values):
    return {
        "samples": values,
        "median": statistics.median(values),
        "p95": sorted(values)[math.ceil(0.95 * len(values)) - 1],
        "min": min(values),
        "max": max(values),
        "sd": statistics.pstdev(values),
    }


def worker(d, times, large):
    from traceweld.offline.core import dump, import_data
    from traceweld.offline.io import parse
    from traceweld.offline.otlp import parse_export
    from traceweld.workbench.files import decode

    from traceweld.workbench.api import render
    from traceweld.workbench.verify import verify

    raw = (d / "native.capture.json").read_bytes()
    b = import_data(raw, "native")
    timed = (d / "instrumented.otlp.json").read_bytes()
    calls = {
        "native import": lambda: dump(import_data(raw, "native")),
        "native open": lambda: decode(raw, False),
        "native verify": lambda: verify(b.facts, b.selection.rules),
        "native serialize": lambda: dump(b),
        "timed import": lambda: dump(import_data(timed)),
        "timed open": lambda: decode(timed, False),
        "render": lambda: render.__wrapped__(2, "deterministic"),
        "cache hit": lambda: render(2, "deterministic"),
    }

    def miss():
        render.cache_clear()
        return render(2, "deterministic")

    calls["cache miss"] = miss
    sizes = [(len(raw), len(dump(b))), (len(timed), len(dump(import_data(timed))))]
    if large:
        calls = {}
        for n in [2, 20, 100, 1024]:
            for deep in [True, False] if n == 1024 else [False]:
                data = case(n, deep)
                key = str(n) + (" deep" if deep else " wide")
                if n == 1024 and not deep:
                    data = data.ljust(1 << 20)
                obj = parse(data)
                bundle = import_data(data)
                sizes.append((key, len(data), len(dump(bundle))))
                calls[key + " normalize"] = lambda obj=obj: parse_export(obj)
                calls[key + " import"] = lambda data=data: import_data(data)
                calls[key + " prepare"] = lambda data=data: decode(data, False)
                calls[key + " serialize"] = lambda b=bundle: dump(b)
        for bad in [case(1025), case(2).ljust((1 << 20) + 1)]:
            try:
                import_data(bad)
            except ValueError:
                continue
            raise RuntimeError("over-limit accepted")
    elapsed = {}
    peaks = {}
    for name, call in calls.items():
        call()
        values = []
        for _ in range(times if "1024" not in name else 10):
            start = time.perf_counter_ns()
            call()
            values.append(time.perf_counter_ns() - start)
        elapsed[name] = values
        alloc = []
        for _ in range(3 if large else 6):
            tracemalloc.start()
            call()
            alloc.append(tracemalloc.get_traced_memory()[1])
            tracemalloc.stop()
        peaks[name] = alloc
    print(
        json.dumps(
            {
                "sizes": sizes,
                "ns": elapsed,
                "allocated": peaks,
                "peak_rss": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
        )
    )


def main():
    if sys.argv[1] == "worker":
        worker(Path(sys.argv[2]), 25, sys.argv[3] == "scale")
        return
    d, old, out = (Path(x).resolve() for x in sys.argv[1:])
    out.mkdir()
    for i in range(5):
        for label, root in [("old", old), ("new", Path.cwd())][:: 1 if i % 2 == 0 else -1]:
            env = {**os.environ, "PYTHONPATH": str(root), "PYTHONHASHSEED": "7"}
            cold = []
            if i < 4:
                for name in ["instrumented", "native"]:
                    t = time.perf_counter_ns()
                    subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "traceweld.offline",
                            "inspect",
                            str(d / (name + ".bundle.json")),
                        ],
                        env=env,
                        cwd=root,
                        stdout=subprocess.DEVNULL,
                        check=True,
                    )
                    cold.append(time.perf_counter_ns() - t)
            record = json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        str(Path(__file__).resolve()),
                        "worker",
                        str(d),
                        "scale" if i == 4 else "small",
                    ],
                    cwd=root,
                    env=env,
                )
            )
            record["cold_ns"] = cold
            (out / f"{label}{i}.json").write_text(json.dumps(record))
            print(label, i, record["peak_rss"], flush=True)
    result = {}
    for label in ("old", "new"):
        data = [json.loads((out / f"{label}{i}.json").read_text()) for i in range(5)]
        result[label] = {
            k: {
                name: describe([v for batch in data for v in batch[k].get(name, [])])
                for name in data[0][k] | data[4][k]
            }
            for k in ["ns", "allocated"]
        }
    (out / "summary.json").write_text(json.dumps(result))


if __name__ == "__main__":
    main()
