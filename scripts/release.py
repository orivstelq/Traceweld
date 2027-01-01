"""Build local source and runtime archives from a reviewed allowlist."""

import argparse
import json
import os
import subprocess
import tempfile
import tomllib
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
NAME = "traceweld-" + VERSION
PUBLIC = ("README.md", "LICENSE", "NOTICE", "NOTES.md", "launch.py")
INPUTS = (ROOT / "scripts/inputs.txt").read_text().splitlines()
WEB = [name for name in INPUTS if name.startswith("apps/web/")]


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def sums(files: dict[str, bytes]) -> bytes:
    return "".join(f"{digest(files[k])}  {k}\n" for k in sorted(files)).encode()


def revision() -> str:
    return digest(sums({k: (ROOT / k).read_bytes() for k in WEB}))[:40]


def write_zip(path: Path, files: dict[str, bytes]) -> dict[str, str]:
    with ZipFile(path, "x") as archive:
        for key, data in sorted(files.items()):
            meta = ZipInfo(f"{NAME}/{key}", date_time=(1980, 1, 1, 0, 0, 0))
            meta.create_system = 3
            meta.external_attr = 0o100644 << 16
            archive.writestr(meta, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    return {k: digest(data) for k, data in files.items()}


def validate(root: Path) -> None:
    pkg = json.loads((root / "apps/web/package.json").read_text())
    lock = tomllib.loads((root / "uv.lock").read_text())
    versions = {
        pkg["version"],
        *(p["version"] for p in lock["package"] if p["name"] == "traceweld-workstation"),
    }
    if versions != {VERSION} or f'VERSION = "{VERSION}"' not in (root / "launch.py").read_text():
        raise ValueError("version drift")
    if (root / "REVISION").read_text() != revision() + "\n":
        raise ValueError("web inputs changed, run scripts/release.py --revision")
    for tool, expected in (
        ("node", "v" + pkg["engines"]["node"]),
        ("pnpm", pkg["packageManager"].split("@")[1]),
    ):
        if subprocess.check_output([tool, "--version"], text=True).strip() != expected:
            raise ValueError("wrong " + tool + " version")
    if len(INPUTS) != len(set(INPUTS)) or any(
        not (root / k).is_file()
        or (root / k).resolve() != root / k
        or Path(k).is_absolute()
        or ".." in Path(k).parts
        or any(
            x in Path(k).parts
            for x in (".local", ".venv", "node_modules", "out", ".next", ".git", "__pycache__")
        )
        for k in INPUTS
    ):
        raise ValueError("nonportable distribution inputs")


def build(root: Path, offline: bool = True, preview: str | None = None) -> None:
    web = root / "apps/web"
    env = {
        k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "LANG", "CI", "PNPM_HOME") if k in os.environ
    }
    env.update(
        NEXT_TELEMETRY_DISABLED="1", TW_BUILD_REVISION=(root / "REVISION").read_text().strip(), TZ="UTC"
    )
    subprocess.run(
        ["pnpm", "install", "--frozen-lockfile", "--ignore-scripts", *(["--offline"] if offline else [])],
        cwd=web,
        env=env,
        check=True,
    )
    for pkg, notice in (
        ("zod", "LICENSE"),
        ("react", "LICENSE"),
        ("react-dom", "LICENSE"),
        ("lucide-react", "LICENSE"),
        ("next", "license.md"),
    ):
        if (web / "node_modules" / pkg / notice).read_bytes() != (
            root / "notices" / pkg / notice
        ).read_bytes():
            raise ValueError("notice drift for " + pkg)
    if preview:
        env.update(NEXT_PUBLIC_BASE_PATH="/traceweld", NEXT_PUBLIC_TW_RECORDINGS=preview)
    subprocess.run(["pnpm", "build"], cwd=web, env=env, check=True)


def package(dest: Path, offline: bool = True) -> str:
    validate(ROOT)
    dest.mkdir(parents=True, exist_ok=False)
    source = {k: (ROOT / k).read_bytes() for k in INPUTS}
    manifest: dict[str, object] = {
        "distribution": NAME,
        "scope": "local candidate",
        "revision": revision(),
    }
    manifest["source"] = write_zip(dest / f"{NAME}-source.zip", source)
    with tempfile.TemporaryDirectory(prefix="tw-build-") as staging:
        root = Path(staging)
        for k, data in source.items():
            path = root / k
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        build(root, offline)
        runtime = {
            k: data
            for k, data in source.items()
            if k.startswith(("traceweld/", "notices/"))
            or k
            in (
                *PUBLIC,
                ".python-version",
                "REVISION",
                "uv.lock",
                "pyproject.toml",
                "docs/engineering/final.md",
                "docs/engineering/corrective.md",
                "docs/engineering/challenge-v2.md",
                "docs/engineering/phase-2.md",
                "docs/engineering/phase-1.md",
                "docs/engineering/evaluation-v1.md",
            )
        }
        out = root / "apps/web/out"
        for prefix in ("_next", "brand", "evidence"):
            for path in (out / prefix).rglob("*"):
                if path.is_file():
                    runtime[path.relative_to(root).as_posix()] = path.read_bytes()
        if "apps/web/out/evidence/index.html" not in runtime:
            raise ValueError("static export missing")
        manifest["workbench"] = write_zip(dest / f"{NAME}-workbench.zip", runtime)
    for key in PUBLIC:
        (dest / key).write_bytes(source[key])
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    checks = sums({p.name: p.read_bytes() for p in dest.iterdir()})
    (dest / "SHA256SUMS").write_bytes(checks)
    return digest(checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--revision", action="store_true")
    target.add_argument("--out", type=Path)
    parser.add_argument("--install", action="store_true", help="allow frozen package downloads")
    args = parser.parse_args()
    if args.revision:
        (ROOT / "REVISION").write_text(revision() + "\n")
    else:
        print(package(args.out, not args.install))
