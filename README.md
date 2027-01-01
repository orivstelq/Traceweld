# Traceweld 0.2.0

[Download v0.2.0](https://github.com/orivstelq/Traceweld/releases/tag/v0.2.0) · [Project website](https://traceweld.sidbajoji.dev/) · [Read-only interactive demo](https://traceweld.sidbajoji.dev/traceweld/evidence/)

The browser demo uses prerecorded synthetic examples. Install the workstation
to inspect an exported trace on your own machine. Follow recorded calls and timings to their source observations.
Standard OTLP spans support description only. Checkout findings require a
separate, complete B1 capture with receipts. Phase rules are the default.
The experimental filter has no demonstrated diagnostic advantage.

## Install the workstation

Use CPython 3.12 and uv. The prebuilt workstation has been verified on
Apple silicon macOS and Linux x86-64. It needs no Node.js, database or API
key. Keep the nine uploaded [release assets](https://github.com/orivstelq/Traceweld/releases/tag/v0.2.0)
in a clean directory. Skip the GitHub-generated source downloads. You can
also download the nine assets with the GitHub CLI.

```sh
mkdir traceweld-0.2.0-delivery
cd traceweld-0.2.0-delivery
gh release download v0.2.0 --repo orivstelq/Traceweld
```

Compare the SHA-256 of SHA256SUMS with the release notes through a trusted
channel. The checks below stop on a mismatch. They verify integrity and do
not authenticate a publisher.

```sh
(
set -eu
PIN=e9affcda997e305479a8d99bd8583c4f1b6329f344129e35e53044a2d6817e11
echo "$PIN  SHA256SUMS" | shasum -a 256 -c -
shasum -a 256 -c SHA256SUMS
unzip traceweld-0.2.0-workbench.zip
export UV_PROJECT_ENVIRONMENT="$PWD/.env-runtime"
uv sync --project traceweld-0.2.0 --no-dev --frozen
.env-runtime/bin/python -I -B launch.py "$PIN" traceweld-0.2.0 --check
.env-runtime/bin/python -I -B launch.py "$PIN" traceweld-0.2.0
)
```

Use --offline with uv when the cache is populated. Keep the environment
outside the runtime. The launcher checks every installed file. Use -B for
additional Python commands inside a verified runtime and write results
elsewhere. Stop the server with Control-C. To roll back, keep the prior
installation intact and use its own environment, verified launcher and pin.
Never unpack one version over another.

## First investigation

Open [the evidence workstation](http://127.0.0.1:4172/evidence/).
**Parallel operations** shows two findings. Choose **Journal barrier** in
the inspector and follow a witness. Use **Table** for exact relative timings.
Choose **Compare** to inspect the three proposers on the same snapshot.
**Guided tour** also covers a broken stream and a locally timed trace.

Select **Open file** for a single uncompressed OTLP/HTTP JSON export or
checkout-b1 capture up to 1 MiB, or a sanitized full bundle up to 4 MiB.
The file is sent to the loopback Python process for validation. No external
provider, database or credential is needed. Only use this on a trusted machine.
Keep inputs and full packets private. A summary still contains timings and
linkable references. Review it before sharing. Clear the local selection from
the investigation list. A startup --bundle stays selected by the server until
the process ends.

## Build from source

Use the source ZIP in a separate directory. Its root name matches the runtime
archive. Use Python 3.12.16, uv 0.13.14, Node 26.15.0 and pnpm 11.25.0.
These commands start in the unpacked source root.

```sh
unset NEXT_PUBLIC_BASE_PATH OPENAI_API_KEY UV_PROJECT_ENVIRONMENT
uv sync --frozen
export NEXT_TELEMETRY_DISABLED=1
export TW_BUILD_REVISION="$(cat REVISION)"
(cd apps/web && pnpm install --frozen-lockfile --ignore-scripts && pnpm typecheck && pnpm build)
.venv/bin/python -B -m traceweld.workbench
```

Add --offline to the two installs with populated caches. REVISION contains
the first 40 hex digits of SHA-256 over the sorted web inputs listed in
scripts/inputs.txt. Each UTF-8 line contains lowercase file SHA-256, two
spaces, repository-relative POSIX path and LF. Recompute after a web change
with `.venv/bin/python scripts/release.py --revision`. The lock covers
development tools beyond the static route. Only the evidence app is built.

## CLI and evaluation

Run without a server from the source root. Choose fresh destinations.

```sh
D=$(mktemp -d)
tw() { .venv/bin/python -m traceweld.offline "$@"; }
tw example instrumented --out "$D/sample.otlp.json"
tw import "$D/sample.otlp.json" --origin instrumented-demo --out "$D/sample.bundle.json"
tw inspect "$D/sample.bundle.json"
tw replay "$D/sample.bundle.json"
tw evaluate --out "$D/development.results.json"
.venv/bin/python -m traceweld.workbench --bundle "$D/sample.bundle.json"
```

Read the [format and limitations](docs/engineering/phase-1.md), [development
protocol](docs/engineering/evaluation-v1.md), [workstation and release
guide](docs/engineering/phase-2.md), NOTES.md, LICENSE and NOTICE. Preserve
the notices directory.

## Qualification and limits

See the [release record](docs/engineering/release-0.2.0.md), [original findings](docs/engineering/final.md)
and [corrective review](docs/engineering/corrective.md). The frozen delivery
includes its pre-release review documents. This page and the release notes
supersede their publication status. Use the v0.2.0 tag when reproducing
the distributed archives.

Each mode matched 9/10 original challenge decisions. Sensitivity was 3/4.
All 3/3 sufficiently observed positives were recovered, and all 6/6 controls
were correctly withheld. The same predictions matched 10/10 decisions when
conditioned on the evidence available. Independent scientific validation is
outstanding. The experimental learned filter has no demonstrated accuracy
advantage over the deterministic default.

From the tagged source tree, run
`bash scripts/final.sh "$NEW_DIRECTORY" "$V011_DELIVERY"` with populated
caches, installed development tools and all three browsers. Each stage keeps
its own output. The command exits nonzero while any gate fails. The separate
public preview requires the checkout with website sources. See the final
record for prerequisites, additional producer tests and measured limits.
