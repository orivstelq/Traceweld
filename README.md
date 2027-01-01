# Traceweld 0.2.0 · local release candidate

Inspect a synthetic checkout incident or open an exported trace on your own
machine. Follow recorded calls and timings to their source observations.
Standard OTLP spans support description only. Checkout findings require a
separate, complete B1 capture with receipts. Phase rules are the default.
The experimental filter has no demonstrated diagnostic advantage.

## Install the workstation

Keep all nine files from one verified delivery in a clean directory. Use
CPython 3.12 and uv. Obtain the SHA-256 of SHA256SUMS separately from a
trusted source. Substitute that digest for PIN below. Compare the first line
before continuing, then stop on any failure. The checks establish integrity.
They cannot authenticate the publisher.

```sh
shasum -a 256 SHA256SUMS
shasum -a 256 -c SHA256SUMS
unzip traceweld-0.2.0-workbench.zip
export UV_PROJECT_ENVIRONMENT="$PWD/.env-runtime"
uv sync --project traceweld-0.2.0 --no-dev --frozen
.env-runtime/bin/python -I -B launch.py PIN traceweld-0.2.0 --check
.env-runtime/bin/python -I -B launch.py PIN traceweld-0.2.0
```

Use --offline with uv when the cache is populated. Keep the environment
outside the runtime. The launcher checks every installed file. Use -B for
additional Python commands inside a verified runtime and write results
elsewhere. Stop the server with Control-C.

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
the notices directory. This candidate has no publication or independent
research qualification.

## Final review

Read the [original findings](docs/engineering/final.md) and the
[corrective review](docs/engineering/corrective.md) together. The 0.2.0 files are for local review only. The current public
download remains [v0.1.1](https://github.com/orivstelq/Traceweld/releases/tag/v0.1.1).

From the reviewed source tree, run
`bash scripts/final.sh "$NEW_DIRECTORY" "$V011_DELIVERY"` with populated
caches, installed development tools and all three browsers. Each stage keeps
its own output. The command exits nonzero while any gate fails. The separate
public preview requires the checkout with website sources. See the final
record for prerequisites, additional producer tests and measured limits.
