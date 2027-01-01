# Phase 2 qualification

| Responsibility | Implementation and evidence | Command |
| --- | --- | --- |
| Preserve replays and development results | workbench/api.py, tests/test_freeze.py, evaluation/manifest-v1.json | .venv/bin/python -m pytest -q and sh tests/examples.sh "$D" |
| Bounded session import and export | workbench/files.py, offline/core.py, tests/test_files.py | .venv/bin/python -m pytest tests/test_files.py |
| Browser contract, timing, decisions | apps/web/app/evidence, apps/web/tests | pnpm test, pnpm typecheck and pnpm lint |
| Interaction, offline operation, accessibility | tests/browser.mjs, tests/matrix.mjs | node tests/matrix.mjs "$D" |
| Clean distribution, integrity, install and rollback | scripts/release.py, scripts/qualify.py, launch.py | .venv/bin/python scripts/qualify.py "$BUILD" |

## Design

Keep the existing synthetic API payloads. Validate server responses before display.
One local import request runs the same Python validation and reconstruction as the CLI.
Keep exact serialized envelopes in tab memory to avoid changing checksums or timestamps.
Use one shared time scale per trace, with an overview for checkout requests and a
separate evidence inspector. Package from explicit public inputs in fresh roots.

## Baseline and provenance

The local candidate targets 0.2.0. GitHub main and the peeled v0.1.1 tag
were both c5900e6024ca06b57901b621b75619d37a4c8da6. The advertised release
branch 2e96b5210d863a6bb8e63b9514b71d27b14ba5c1 is a parent of the merge.
No newer public candidate was advertised. The verified Phase 1 working
checkout stayed on feature/offline-evidence-v0.2.0. The initial uncommitted
patch passed the reverse applicability check before edits. Its SHA-256 was
d5268ae0aaf5d7d33a8bdd52f2cadd802c402eb650ee230a760d5af52bfb84ea.
The pre-change run passed 81 Python tests, 58 development scores, TypeScript
and three startup-file examples against the existing static export.

The old evidence page consumed synthetic capture, report, proposal and legacy
fields without runtime decoding. It rendered ingress duration at task time,
a separate observation list and an inspector. The local viewer used a second
model. Both fetched from FastAPI. The standalone static output contains
evidence, brand and _next. Shared console styles are no longer imported or
packaged. The candidate uses existing system fonts, theme tokens, Lucide,
native controls and Zod 4.6.7 from the frozen lock. The Zod license was added.
The pnpm lock and all prior notice files are unchanged. The sole uv.lock
delta is the local project version. No extra inference component is installed.

## Walkthrough and 90-second demo

Start from the [installation steps](../../README.md). The loopback server
redirects / to /evidence/. On a narrow screen the top-left button opens the
replay list and **Evidence inspector** opens the details. Escape returns
focus. Arrow keys, Home and End move through lists. Tab reaches individual
controls. No account or hosted example is required.

1. **0–30 seconds.** Start **Guided tour**. In Parallel operations compare
   peak ingress with its measured baseline. Choose Journal barrier. Select
   each witness and expand supporting records to reach the comparisons.
   Zoom into the task, compare concurrent intervals and reset. Table lists
   times. Observations links a receipt back to its finding.
2. **30–60 seconds.** Choose Next for Producer gap. Follow Failed checks
   and compare producer and consumer counters. Compare the three proposers.
   A discarded candidate can add MISSING_PROPOSAL. No proposer repairs
   continuity. All claims remain withheld.
3. **60–90 seconds.** Choose Next. A manual instrument records two real
   local operations around a controlled sleep and imports their OTLP JSON.
   Inspect the catalog child and exact nanoseconds. There is no measured
   baseline or mechanism claim. Export the full local bundle and reopen with
   Open file. Finish the tour and clear the local selection.

## Data paths

```text
Synthetic replay index
    → 3 cancellable GETs → replay-1 header + unchanged body
    → runtime schema + same-snapshot and citation checks
    → selection, comparison, inspection → replay packet or summary

File chooser / CLI startup bundle / timed local example
    → bounded same-origin loopback POST → Phase 1 parser and validation
        spans only        → timing, links, quality
        compatible native → verifier × 3
    → traceweld-open-1 → tab memory → current original envelope or summary

Allowlisted public inputs → REVISION → clean static build
    ├─ source ZIP with tests and scripts
    └─ runtime ZIP with evidence, brand and _next
       → per-file manifest + companion files → SHA256SUMS → separately verified pin
```

**Replay.** GET /api/engineering/replay/{index}?mode=deterministic,
learned or combined keeps its no-store header and 54-entry synthetic-only
cache. The browser requires matching modes, snapshots and capture content.
It times out after ten seconds, aborts superseded requests and ignores late
responses. A full synthetic export has version traceweld-replay-1, index and
replay. Reopening compares the payload with that installed example. An
unrecognized revision or altered report cannot substitute for a demo.

**Files.** GET /api/engineering/bundle returns the startup-selected envelope
or 204. POST /api/engineering/open has no path argument. The client sends an
uncompressed application/json body and X-Traceweld-File of json, bundle or
demo. The server checks the actual peer, host, origin, fetch site when present,
declared length and streamed byte count. Proxy header trust is off. json is
limited to 1 MiB. bundle permits 4 MiB and always checks the envelope. demo
requires an empty body. Errors use traceweld-error-1 with bounded diagnostics.
The successful traceweld-open-1 response contains selected and packets, or a
validated synthetic index and mode. Packet strings preserve the exact Python
serialization including decimal nanoseconds, checksums and numeric types.
The UI uses traceweld-bundle-1 for full local exports. Summary exports use
traceweld-summary-1 with a snapshot digest, mode, provenance, limitations,
relative operation timings and references. A summary cannot be replayed.

**Limitations.** See the [Phase 1 contract](phase-1.md) for accepted fields,
budgets and the separate CLI sidecar workflow. No protobuf binary, compressed
files, arbitrary JSON logs, remote URLs, NDJSON, multipart or multi-file joins
in the chooser. A failed file does not replace the previous snapshot. Cancel
discards a pending result. A started synchronous validation may finish in
memory after disconnect. No POST file is retained by the server. Reset clears
the tab's local selection. Stop a --bundle process to release its startup
snapshot. Masked data and exact timestamps can still be sensitive. No public
hosting, cross-origin access, telemetry, shared upload cache or file logging.
Localhost is a trust boundary, not an authenticated multiuser service.

## Evaluation and local qualification

The [public protocol](evaluation-v1.md) was unchanged. Run
`.venv/bin/python -m traceweld.offline evaluate --out /tmp/tw-new.results.json`
with a fresh destination. The v1 manifest digest is
f3ab1e892669c0b78d406fcf72ce9c68eca9b18e4b3679a031011d728f137e07.
The rerun matched the full Phase 1 result excluding latency_ns fields.
Each mode matched six positive sets, withheld on eight controls, and made
no false control claims. Proposals were 18, 12 and 18. The 14 timing alarm
and two observation checks bring the total to 58. The 13 development groups
share authorship. The older numbers in NOTES.md describe a different historical
comparison. No independent review, user study or ML advantage is established.

The normal window has no material symptom. Duplicate sequence and missing
timer controls fail different checks. The single witness lacks repetition.
The partial case withholds all results because the final path lacks recovery.
The scheduler and lock controls share observations and leave unexplained time.
The paired phase increases in the ambiguous case have no isolated witnesses.
The counter-mismatch replay shows conflicting evidence even when a candidate
is proposed. No data or labels were changed to resolve these cases.

### Reproduction

Run from the source root with the README tool versions and populated caches.
The test runners use Playwright's matching browsers by default. TW_CHROMIUM,
TW_FIREFOX and TW_WEBKIT can select existing matching local executables.
Use fresh output directories. Run the measurements serially with no other
load job in progress.

```sh
unset UV_PROJECT_ENVIRONMENT OPENAI_API_KEY NEXT_PUBLIC_BASE_PATH
export NEXT_TELEMETRY_DISABLED=1
export TW_BUILD_REVISION="$(cat REVISION)"
uv sync --offline --frozen
uv lock --offline --check
.venv/bin/python -m pytest -q
D=$(mktemp -d)
sh tests/examples.sh "$D"
PYTHONPATH=. .venv/bin/python tests/distributions.py "$D"
PYTHONPATH=. .venv/bin/python tests/benchmark.py "$D"
(cd apps/web && pnpm install --offline --ignore-scripts --frozen-lockfile && pnpm typecheck && pnpm lint && pnpm test && pnpm build)
node tests/browser.mjs "$D"
node tests/matrix.mjs "$D"
```

Results on Apple M2, arm64 macOS 27.3, CPython 3.12.16, uv 0.13.14,
Node 26.15.0 and pnpm 11.25.0. Python passed 84 tests with one Starlette
TestClient deprecation warning. Mypy 2.5.0 passed 30 source files with
`mypy --python-executable .venv/bin/python traceweld`. Ruff 0.17.8 passed on
changed Python, scripts and tests. TypeScript, ESLint, 20 Vitest contracts and
the static webpack build passed. All original HTTP and 660 simulator reports
matched the frozen tests. Chromium checked all 54 displayed decisions against
the API including 48 accepted claim bindings and 18 withheld outcomes.

Playwright used cached Chromium 160.0.8195.19, Firefox 162.0 and WebKit 27.2,
with 360, 768, 1280 and 1920 pixel viewports, reduced motion, light and dark
themes and 200% CSS zoom. 33 screenshots and 18 axe scans were collected.
No reported violations in the selected WCAG A and AA rules. Some contrast
checks required visual inspection. This is engineering evidence only.
No native Safari, physical mobile hardware or other operating system claim.

Earlier runs exposed a visible-label mismatch, 200% layout overflow and
a Firefox profile startup failure. Text equivalents now follow visible labels,
layout uses measured body width and Firefox uses an isolated disposable home.
Manual review found crowded nanosecond labels on the waterfall. Both time
axes now measure their labels and drop intermediate ticks when space is
limited. Exact offsets remain available in the table. The matrix checks
visible tick spacing at each capture.
The startup test waits for responsive layout to settle. The error locator is
scoped to main because Next also adds an alert. Initial failure reports and
retests remain outside the archives. The clean-run checks include malformed
inputs, cancellation, stale responses, redaction, file round trips, keyboard
navigation, import clearing, empty browser stores and no outside app requests.

### Timing and memory

Each row uses 25 sequential elapsed samples, then 25 separate tracemalloc
samples. Median and empirical p95 are shown. Open covers server-side decode
and preparation of modes. Import and inspect include encoding. No network,
filesystem publication, browser drawing, process RSS or allocator outside
Python is measured here.

| Path | Input bytes | ms median / p95 | Peak Python bytes median / p95 |
| --- | ---: | ---: | ---: |
| Timed OTLP import | 588 | 0.151 / 0.180 | 15,833 / 16,045 |
| Timed OTLP open | 588 | 0.174 / 0.233 | 19,214 / 19,376 |
| Trace bundle inspect | 1,640 | 0.154 / 0.234 | 20,327 / 20,437 |
| Native import | 22,075 | 4.864 / 5.572 | 448,205 / 448,417 |
| Native open | 22,075 | 14.321 / 18.690 | 608,373 / 615,822 |
| Native bundle inspect | 28,799 | 4.346 / 4.982 | 501,940 / 502,388 |
| Uncached replay 2 | generated | 2.082 / 2.401 | 363,811 / 363,811 |

Five fresh CLI inspections gave median 210.84 ms (200.51–361.32) and
212.33 ms (202.57–224.21) for timed and native data. Filesystem caches may
be warm. The real timed child observed 35.010 ms around a 25 ms sleep.
These small examples do not establish throughput limits or investigation speed.

## Local distribution and rollback

Use a new empty parent directory. The first command regenerates the web input
identifier. The qualification command builds and compares two complete
deliveries. Use --previous with a verified folder of all nine v0.1.1 release
assets. No release files are fetched by the script.

```sh
.venv/bin/python scripts/release.py --revision
BUILD=$(mktemp -d)
.venv/bin/python scripts/qualify.py "$BUILD/candidate" --previous "$PREVIOUS"
```

The script checks all allowlisted sources, separate fresh Next builds, ZIP
member hashes, two external runtime installations, source installation,
launcher integrity, four negative checks, actual loopback responses and an
installed Chromium smoke test. A separate verification.json beside A and B
records a successful run. Keep it outside the nine delivery files and verify
the pin through a trusted channel. A standalone build can be made with
`.venv/bin/python scripts/release.py --out "$BUILD/single"`. Offline installs
are the default. Use --install only when dependency downloads are intended.

For rollout keep the new nine files together, verify the pin before running
the launcher, use a new environment, open Parallel operations and test a
local example. Retain the old folder. Stop the new process before starting
v0.1.1 using its original PIN, launch.py and environment. Preserve user
bundles separately. The old version can replay its synthetic data only.
No database migration or file conversion is required.

Functionality and artifact checks are local gates. Platform evidence is
limited to the matrix above. Scientific qualification requires genuinely
independent authors and a frozen review. Publication is a separate decision.
The read-only, manually dispatched workflow has no required secrets and has
not been dispatched. Running hosted jobs, creating a PR, tagging and
publishing need separate authorization.
