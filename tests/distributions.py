"""Serial diagnostic sample, no concurrent jobs. Only use generated example paths."""

import json
import sys
import tracemalloc
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from traceweld.offline.core import dump, import_data, load
from traceweld.workbench.files import decode

from traceweld.workbench.api import render


def stats(values):
    return {
        "n": len(values),
        "median": median(values),
        "p95": sorted(values)[int(len(values) * 0.95)],
        "max": max(values),
        "samples": values,
    }


def profile(call, data):
    call(data)
    elapsed = []
    memory = []
    for _ in range(25):
        start = perf_counter_ns()
        call(data)
        elapsed.append(perf_counter_ns() - start)
    for _ in range(25):
        tracemalloc.start()
        call(data)
        memory.append(tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    return {"bytes": len(data), "ns": stats(elapsed), "peak_python_bytes": stats(memory)}


def main(d: Path):
    result = {}
    for name in ("native", "instrumented"):
        raw = (d / (name + (".capture.json" if name == "native" else ".otlp.json"))).read_bytes()
        result[name + " import"] = profile(
            lambda data, kind=name: dump(import_data(data, "native" if kind == "native" else "otlp")), raw
        )
        result[name + " open"] = profile(lambda data: decode(data, False), raw)
        result[name + " inspect"] = profile(
            lambda data: dump(load(data)), (d / (name + ".bundle.json")).read_bytes()
        )
    result["render"] = profile(lambda _: render.__wrapped__(2, "deterministic"), b"")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
