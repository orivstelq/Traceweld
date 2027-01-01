"""Compare independent builds, launch both products, reinstall and roll back."""

import argparse
import ast
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
from zipfile import ZipFile

from release import NAME, ROOT, build, digest, package

OLD = "traceweld-0.1.1"
OLD_PIN = "c2ad7296c67e3b91aa00ca53cb03db53d21e4f3306e937f78a2b984bbdde6c85"
BASE = "http://127.0.0.1:4172"
HTTP = build_opener(ProxyHandler({}))


def check(ok: object, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def checksums(folder: Path) -> dict[str, str]:
    return {p.name: digest(p.read_bytes()) for p in sorted(folder.iterdir()) if p.is_file()}


def verify(folder: Path, pin: str) -> None:
    data = (folder / "SHA256SUMS").read_bytes()
    check(digest(data) == pin, "pin mismatch")
    for line in data.decode().splitlines():
        expected, key = line.split("  ")
        check(Path(key).name == key and digest((folder / key).read_bytes()) == expected, "asset mismatch")


def unpack(folder: Path, name: str, target: Path, kind: str = "workbench") -> Path:
    target.mkdir()
    with ZipFile(folder / f"{name}-{kind}.zip") as archive:
        for info in archive.infolist():
            check(
                info.filename.startswith(name + "/") and ".." not in Path(info.filename).parts,
                "invalid path",
            )
        archive.extractall(target)
    root = target / name
    expected = json.loads((folder / "manifest.json").read_bytes())[kind]
    actual = {
        p.relative_to(root).as_posix(): digest(p.read_bytes()) for p in root.rglob("*") if p.is_file()
    }
    check(expected == actual, "manifest mismatch")
    return root


def sync(root: Path, dev: bool = False, offline: bool = True) -> Path:
    env = root.parent / "env"
    subprocess.run(
        [
            "uv",
            "sync",
            "--project",
            str(root),
            "--frozen",
            *(["--offline"] if offline else []),
            *([] if dev else ["--no-dev"]),
        ],
        check=True,
        env={**os.environ, "UV_PROJECT_ENVIRONMENT": str(env)},
    )
    return env / "bin/python"


@contextmanager
def online(cmd: list[str], root: Path):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 4172))
    proc = subprocess.Popen(cmd, cwd=root)
    try:
        for _ in range(160):
            check(proc.poll() is None, "server exited")
            try:
                with HTTP.open(BASE + "/", timeout=2) as response:
                    check(
                        response.url == BASE + "/evidence/" and b"Traceweld" in response.read(),
                        "missing page",
                    )
                break
            except URLError:
                time.sleep(0.1)
        else:
            raise RuntimeError("startup timeout")
        yield
    finally:
        proc.terminate()
        proc.wait(timeout=15)


def smoke(cmd: list[str], root: Path, previous: bool = False) -> None:
    oracle = json.loads((ROOT / "tests/fixtures/replay-v1.json").read_bytes())["http"]
    tree = ast.parse((root / "traceweld/workbench/api.py").read_text())
    order = next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "REPLAYS"
    )
    check(len(order) == 18 and set(order) == set(oracle), "unexpected replay catalogue")
    with online(cmd, root):
        for index in range(18):
            for mode in ("deterministic", "learned", "combined"):
                with HTTP.open(f"{BASE}/api/engineering/replay/{index}?mode={mode}", timeout=5) as r:
                    data = r.read()
                    key = json.loads(data)["report"]
                    check(
                        r.headers["Cache-Control"] == "no-store" and key["snapshot"], "invalid response"
                    )
                    check(digest(data) == oracle[order[index]][mode]["bytes"], "replay drift")
        subprocess.run(
            ["node", "tests/installed.mjs", "previous" if previous else "candidate"], cwd=ROOT, check=True
        )


def runtime(folder: Path, name: str, pin: str, target: Path, offline: bool) -> None:
    verify(folder, pin)
    root = unpack(folder, name, target)
    python = sync(root, offline=offline)
    launch = [str(python), "-I", "-B", str(folder / "launch.py"), pin, str(root)]
    subprocess.run([*launch, "--check"], check=True)
    smoke(launch, root, name == OLD)
    if name == OLD:
        return

    # Only mutate disposable copies.
    def rejects(command: list[str]) -> None:
        result = subprocess.run([*command, "--check"], check=False, capture_output=True)
        check(result.returncode != 0 and b"ValueError" in result.stderr, "mismatch accepted")

    rejects([*launch[:-2], "0" * 64, str(root)])
    changed = target / "changed"
    shutil.copytree(root, changed)
    (changed / "REVISION").write_text("mismatch")
    rejects([*launch[:-1], str(changed)])
    missing = target / "missing"
    shutil.copytree(root, missing, ignore=shutil.ignore_patterns("REVISION"))
    rejects([*launch[:-1], str(missing)])
    extra = target / "extra"
    shutil.copytree(root, extra)
    (extra / "unexpected.txt").write_bytes(b"x")
    rejects([*launch[:-1], str(extra)])
    altered = target / "delivery"
    shutil.copytree(folder, altered)
    (altered / "NOTICE").write_text("changed")
    rejects([*launch[:3], str(altered / "launch.py"), pin, str(root)])
    subprocess.run(
        [str(python), "-B", "-m", "traceweld.offline", "evaluate", "--out", str(target / "results.json")],
        check=True,
        cwd=root,
    )
    local = [str(python), "-B", "-m", "traceweld.offline"]
    sample = target / "sample.otlp.json"
    packet = target / "sample.bundle.json"
    subprocess.run([*local, "example", "instrumented", "--out", sample], cwd=root, check=True)
    subprocess.run([*local, "import", sample, "--out", packet], cwd=root, check=True)
    for cmd in ("inspect", "replay"):
        check(
            subprocess.check_output([*local, cmd, packet], cwd=root).strip() == packet.read_bytes(),
            "CLI drift",
        )
    with online([*launch, "--bundle", str(packet)], root):
        subprocess.run(["node", "tests/installed.mjs", "trace", str(packet)], cwd=ROOT, check=True)
    subprocess.run([*launch, "--check"], check=True)
    print("PASS runtime, immutable demo corpus, CLI evaluation and five mismatch checks", flush=True)


def qualify(dest: Path, previous: Path | None, offline: bool) -> None:
    dest.mkdir(parents=True, exist_ok=False)
    a, b = dest / "A", dest / "B"
    pin = package(a, offline)
    other = package(b, offline)
    check(pin == other and checksums(a) == checksums(b), "independent build drift")
    print("PASS identical deliveries", pin, flush=True)
    with tempfile.TemporaryDirectory(prefix="tw-install-") as tmp:
        work = Path(tmp)
        runtime(a, NAME, pin, work / "first", offline)
        runtime(b, NAME, pin, work / "reinstalled", offline)
        src = unpack(a, NAME, work / "source", "source")
        python = sync(src, dev=True, offline=offline)
        subprocess.run([str(python), "-B", "-m", "pytest", "-q"], cwd=src, check=True)
        build(src, offline)
        smoke([str(python), "-B", "-m", "traceweld.workbench"], src)
        print("PASS clean source installation", flush=True)
        if previous:
            runtime(previous, OLD, OLD_PIN, work / "rollback", offline)
            print("PASS rollback to unchanged v0.1.1", flush=True)
        else:
            print("Rollback untested, pass --previous with the nine original assets")
    (dest / "verification.json").write_text(
        json.dumps(
            {"pin": pin, "assets": checksums(a), "previous": OLD_PIN if previous else None}, indent=2
        )
        + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    qualify(args.dest.resolve(), args.previous.resolve() if args.previous else None, not args.install)
