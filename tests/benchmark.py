"""Sequential process-start and in-process measurements. Use generated examples only."""

import json
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from traceweld.offline.core import dump, import_data, load

from traceweld.workbench.api import render


def measure(call, n):
    samples = []
    for _ in range(n):
        start = perf_counter_ns()
        call()
        samples.append((perf_counter_ns() - start) / 1e6)
    return {
        "n": n,
        "median_ms": round(median(samples), 4),
        "min_ms": round(min(samples), 4),
        "max_ms": round(max(samples), 4),
    }


def main(folder: Path):
    stats = {}
    for source in ("instrumented", "native"):
        path = folder / (source + ".bundle.json")
        raw = path.read_bytes()

        def cold(path=path):
            subprocess.run(
                [sys.executable, "-m", "traceweld.offline", "inspect", path],
                check=True,
                stdout=subprocess.DEVNULL,
            )

        def warm(raw=raw):
            return dump(load(raw))

        assert warm() == raw
        stats[source + "_cli"] = measure(cold, 5)
        stats[source + "_inspect"] = measure(warm, 50)
        kind = "native" if source == "native" else "otlp"
        data = (
            folder / (source + (".capture.json" if source == "native" else ".otlp.json"))
        ).read_bytes()

        def convert(data=data, kind=kind):
            return dump(import_data(data, kind))

        convert()
        stats[source + "_import"] = measure(convert, 50)

    def miss():
        return render.__wrapped__(2, "deterministic")

    def hit():
        return render(2, "deterministic")

    assert miss() == hit()
    stats["render_uncached"] = measure(miss, 50)
    stats["render_cached"] = measure(hit, 500)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
