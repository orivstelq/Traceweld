"""Validate a local distribution against an independently pinned SHA256SUMS."""

import argparse
import os
import sys
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
VERSION = "0.2.0"


def verify(pin: str, root: Path) -> None:
    sums = (HERE / "SHA256SUMS").read_bytes()
    if sha256(sums).hexdigest() != pin:
        raise ValueError("Unrecognized checksum file")
    for line in sums.decode().splitlines():
        expected, name = line.split("  ")
        path = HERE / name
        if path.is_symlink() or not path.is_file() or sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Delivery mismatch " + name)
    with ZipFile(HERE / f"traceweld-{VERSION}-workbench.zip") as z:
        contents = {Path(n).relative_to("traceweld-" + VERSION): n for n in z.namelist()}
        observed = {p.relative_to(root) for p in root.rglob("*") if p.is_symlink() or not p.is_dir()}
        if root.is_symlink() or len(contents) != len(z.namelist()) or observed != contents.keys():
            raise ValueError("Unexpected installation contents")
        for rel, member in contents.items():
            path = root / rel
            if path.is_symlink() or not path.is_file() or path.read_bytes() != z.read(member):
                raise ValueError("Runtime mismatch " + rel.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pin")
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--bundle", type=Path)
    args = parser.parse_args()
    verify(args.pin, args.runtime)
    print("Delivery and runtime match the pinned distribution.", flush=True)
    if not args.check:
        extra = ["--bundle", str(args.bundle.absolute())] if args.bundle else []
        os.chdir(args.runtime)
        os.environ.pop("OPENAI_API_KEY", None)
        os.environ.update(
            TW_EVALUATION="offline", TRACEWELD_AI_ENABLED="false", TRACEWELD_LIVE_API_ENABLED="false"
        )
        os.execv(sys.executable, [sys.executable, "-B", "-E", "-s", "-m", "traceweld.workbench", *extra])
