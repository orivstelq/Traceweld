"""Work locally with bounded evidence. No server or provider required."""

import argparse
import sys
from pathlib import Path
from typing import Never

from .core import dump, import_data, load, replay
from .examples import example
from .io import INPUT, OUTPUT, Invalid, bounded, publish, read, require


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        self.exit(2, "Invalid arguments. See --help.\n")


def main() -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("import", "inspect", "replay", "example", "evaluate"):
        p = sub.add_parser(cmd)
        if cmd in ("import", "inspect", "replay"):
            p.add_argument("file", type=Path)
        if cmd in ("import", "example", "evaluate"):
            p.add_argument("--out", type=Path, required=True)
        if cmd in ("example", "import"):
            p.add_argument("--sidecar", type=Path)
        if cmd == "import":
            p.add_argument("--format", choices=["otlp", "native"], default="otlp")
            p.add_argument("--origin", choices=["user", "instrumented-demo", "synthetic"], default="user")
        if cmd == "example":
            p.add_argument("which", choices=["instrumented", "native", "incomplete", "bridge"])
        if cmd == "replay":
            p.add_argument("--mode", choices=["deterministic", "learned", "combined"])
    args = parser.parse_args()
    if args.cmd == "example":
        raw, side = example(args.which)
        require(bool(side) == bool(args.sidecar), "only bridge requires --sidecar")
        publish(args.out, raw)
        if side:
            publish(args.sidecar, side)
    elif args.cmd == "import":
        b = import_data(
            read(args.file, INPUT), args.format, read(args.sidecar) if args.sidecar else None, args.origin
        )
        publish(args.out, dump(b))
        print(b.level, b.disposition, b.content_sha256)
    elif args.cmd == "evaluate":
        from traceweld.evaluation.run import evaluate

        results = evaluate()
        publish(args.out, bounded(results))
        print("PASS" if results["passed"] else "FAIL", len(results["cases"]), "case results")
        return 0 if results["passed"] else 1
    else:
        b = load(read(args.file, OUTPUT))
        if args.cmd == "replay":
            b = replay(b.source, b.facts, args.mode or b.mode or "deterministic")
        sys.stdout.buffer.write(dump(b) + b"\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Invalid as error:
        sys.exit(str(error))
    except FileExistsError:
        sys.exit("Destination exists. Choose a new path.")
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        sys.exit("Invalid evidence or inaccessible local file.")
