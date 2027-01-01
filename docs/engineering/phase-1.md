# Phase 1 engineering record

| Requirement | Source and evidence | Reproduction |
| --- | --- | --- |
| Preserve synthetic HTTP and all patterns | workbench/api.py, simulator.py, tests/test_freeze.py, tests/fixtures/replay-v1.json | python -m pytest tests/test_freeze.py |
| Preserve decision boundaries | measure.py, ranking.py, verify.py, tests/test_decisions.py | python -m pytest tests/test_decisions.py |
| Import, minimize and reproduce | traceweld/offline, tests/test_import.py | python -m pytest tests/test_import.py |
| Workstation integration | workbench/__main__.py, apps/web/app/evidence, tests/test_workstation.py | pnpm typecheck and pnpm build in apps/web |
| Public development evaluation | traceweld/evaluation, tests/test_evaluation.py | python -m traceweld.offline evaluate --out /tmp/tw-results.json |

## Design decision

Keep the synthetic API and verifier contracts fixed. Normalize offline evidence into
two disjoint types. Rebuild derived views and findings from masked facts on read.
The workstation can open a selected local bundle without receiving raw exports.

## Checkout and baseline

Public [Traceweld](https://github.com/orivstelq/Traceweld) main and peeled v0.1.1
both resolve to `c5900e6024ca06b57901b621b75619d37a4c8da6`. The release branch
at `2e96b5210d863a6bb8e63b9514b71d27b14ba5c1` is a parent of that merge.
No newer branch or candidate tag was advertised. There is no source delta
from the audit. The supplied outer checkout belongs to a separate local history.
The public work is isolated in a separate clone on
`feature/offline-evidence-v0.2.0`. No package version bump or release was made.

Read-only checks included `git remote -v`, `git status -sb`, `git worktree list`,
`git rev-parse HEAD`, `git ls-remote origin HEAD 'refs/heads/*' 'refs/tags/v0.*'`,
`git merge-base --is-ancestor v0.1.1 HEAD` and `git ls-files`.
The public tree has README, NOTES, license and notices, Python source,
launch.py, web inputs and both locks. It has no AGENTS.md, public test files,
Makefile, CI, release builder, study scorer or signed qualification artifacts.
The original documentation and legacy results remain intact.

### Pre-change observations

- CPython 3.12.16, frozen uv.lock. Pytest exited 5 with no tests collected.
  The new oracle was recorded against unchanged release software.
- Fresh pnpm typecheck failed with TS2591 for node:fs and process in layout.tsx.
  Explicit Node types in tsconfig use the existing locked definitions.
- The baseline web input revision is `8906d5d944a0428472dcc8c47e12ea04bab9d4e6`.
  The candidate web input revision is `27562b54066347670f8cbd5e55b92486240244a0`.
  These are sorted web-input checksum identifiers. Git provenance is separate.

### Paths and boundaries

```text
pinned ZIP → launch.py integrity check → offline flags → workbench.__main__
source build → pnpm build → apps/web/out → loopback static /evidence/
                                              │
synthetic replay GET → simulate(21,row) → Capture → measure → segment → rank
                                              │                   → order(FIT)
                                              ├→ verify(selected) → Report
                                              └→ hierarchical.investigate → legacy

offline import → size/depth/JSON checks
    ├─ OTLP → Traces → describe → timing, parent edges, quality
    └─ explicit native or verified bridge → masked Capture → preflight
                                                  → select → verify → Report
both → versioned bundle → atomic file → load and recompute → CLI or opt-in GET
manual interventions → Capture → three selections → independent scorer ← manifest
```

The prebuilt launcher checks a separately pinned manifest, ZIP contents and
installed bytes before starting the module. It still describes 0.1.1 archives.
Run this candidate from source. No archive was assembled or qualified.
The source server binds 127.0.0.1:4172 with trusted hosts and access logging off.
The default HTTP replay route keeps its 54-entry cache and no-store responses.
The only new route, GET /api/engineering/bundle, serves one prevalidated masked
snapshot or 204. No upload, path parameter, remote storage, listener for imports
or automatic remediation. Anyone able to access the local endpoint can read
the selected data while it is running. Use a trusted machine and stop after use.

workbench/contracts defines the B1 types. robustness/schema filters event time,
receipt cutoff and crossing intervals. research/contracts supplies frozen strict
models, canonical JSON, digests and IDs. measure reconstructs phases and calls
reliability/signals.union_ms for overlapping intervals. segment separates bursts
after two comparable recoveries. rank proposes phases at excess ≥100 ms.
ranking.order applies fixed weights, with a 0.5 experimental sigmoid cutoff or
an ordering of the whole pool. No score calibration or fitting was performed.
verify remeasures the snapshot, checks episode scope, matches the full ≥150 ms
phase refs and requires at least two distinct trace witnesses. Each must have
≥150 ms excess elapsed time and competing phase excess ≤10 ms. Any issue
withholds every claim. Stream completeness is a narrow telemetry condition.
A complete report can withhold on ambiguity or have no material symptom.
hierarchical, capabilities, stabilization and robustness.engine feed the older
comparison path. The offline importer excludes that comparison from its decisions.

| Regression at fixed release inputs | Observed |
| --- | --- |
| Family 21 HTTP, 18 × 3, fresh hash seeds 7 and 219 | All semantic and byte digests match |
| Model, content type, no-store, default, invalid index/mode, uncached and mixed-mode repeat | Passed |
| Families 0–9 × 22 × 3 | 220 inputs, 660 reports |
| Different proposal sequences / canonical sets | 86 / 50 |
| Different abstention objects | 50 |
| Different accepted sequences / canonical sets | 0 / 0 |

There is no drift against the audited counts. In 36 windows only proposal
ordering changes. For gap and conflict the rules still propose the delayed phase.
The filter drops it, so verification adds MISSING_PROPOSAL alongside the
existing continuity or contradiction codes and residual symptoms. Selection
records filtered_out separately from upstream_absent. The original response
format stays frozen. The simulator rows and seeds are development material.

## Commands

From the public project root, choose a fresh local directory for every run.
The examples need no network after dependency setup. Omit --offline only for
an authorized package installation if caches are empty.

```sh
unset UV_PROJECT_ENVIRONMENT OPENAI_API_KEY NEXT_PUBLIC_BASE_PATH
uv sync --frozen --offline
uv lock --check --offline
D=$(mktemp -d)
tw() { .venv/bin/python -m traceweld.offline "$@"; }
tw example instrumented --out "$D/measured.otlp.json"
tw import "$D/measured.otlp.json" --origin instrumented-demo --out "$D/measured.bundle.json"
tw inspect "$D/measured.bundle.json"
tw replay "$D/measured.bundle.json"
tw example incomplete --out "$D/partial.otlp.json"
tw import "$D/partial.otlp.json" --origin synthetic --out "$D/partial.bundle.json"
tw example native --out "$D/native.capture.json"
tw import "$D/native.capture.json" --format native --origin synthetic --out "$D/native.bundle.json"
tw replay "$D/native.bundle.json" --mode combined
tw example bridge --out "$D/other.otlp.json" --sidecar "$D/other.capture.json"
tw import "$D/other.otlp.json" --sidecar "$D/other.capture.json" --origin synthetic --out "$D/other.bundle.json"
tw evaluate --out "$D/development.results.json"
```

For your own export use `tw import /absolute/path/to/export.json --out "$D/user.bundle.json"`.
Default origin is user. Keep the original outside the repository. Inspect
validates and emits the full envelope to stdout. Replay recomputes it, optionally
with deterministic, learned or combined for native data. A trace-only replay
has no proposer. Example instrumented uses a manual context manager, wall-clock
nanoseconds, fresh IDs and a real 25 ms sleep inside checkout → catalog. The
measured child took 35.035 ms in this run. Scheduler delay varies. The other
examples are deterministic synthetic data. incomplete and native double as
small web fixtures. The bridge and native normalized content digests matched.

## Contract and limits

The bounded subset follows [OTLP/HTTP JSON encoding](https://opentelemetry.io/docs/specs/otlp/#json-protobuf-encoding)
and the [trace message definitions](https://github.com/open-telemetry/opentelemetry-proto/blob/main/opentelemetry/proto/trace/v1/trace.proto).
It takes one UTF-8 ExportTraceServiceRequest object with lowerCamelCase
resourceSpans → scopeSpans → spans arrays and at least one span. Resource and
scope metadata are optional. Unknown message fields are ignored. Duplicate JSON
keys, non-finite numbers, malformed objects and unsupported known values fail.
No gzip, protobuf binary, NDJSON, remote transport or streaming pagination.

| Budget | Limit and behavior |
| --- | --- |
| Input / sidecar | 1 MiB each, checked before decoding |
| JSON containers | 24 deep, checked before parsing |
| Spans | 1,024 total before deduplication, 1,024 per container array |
| Attributes | 64 per record, 4,096 total, unique nonempty keys |
| Auxiliary records | 64 links and 64 events per span, 2,048 combined |
| Recognized strings | 4,096 code points each |
| Native | 1–96 records with exactly matching receipts, ≤6 service ends, ≤2 attempts per task |
| Output / validated bundle input | 4 MiB, no truncation or partial publication |

Trace and span IDs are nonzero hex, 32 and 16 digits respectively, case
insensitive. An absent or empty parent denotes a root. Other parents share
the trace's namespace. Links require both IDs and never become parent edges.
Times use unsigned 64-bit integer nanoseconds as JSON integers or decimal
strings. Start must be positive and end ≥ start. Decimal strings in the bundle
preserve precision in browsers. Only graphic proportions use floating point.
Span kind 0–5 and status 0–2 are integers. Omitted status stays unset.
Attribute values support one scalar string, bool, signed int64 or finite
double. Byte strings, arrays and key-value lists are rejected. Event names
and times are checked. Events are ordered by timestamp. Input position never
establishes receipt order. Flags and trace state are checked for type only.

The identity is (trace, span). Equal duplicates collapse with a notice.
Conflicts reject the whole import. Missing parents, cycles, external links,
possible skew or asynchronous work, out-of-range events, missing service names
and dropped attributes, events or links remain descriptive with quality flags.
Every OTLP-only window has unknown completeness and receipt order. Ordering
uses masked trace, start and ref. Direct child intervals are clipped to the
parent and unioned with integer arithmetic. Durations across service, operation
and kind use min, lower median and max. Unknown service is one unresolved bucket.
Neither links nor chronology prove dependency blocking. No baselines, counters,
attempts, leases, recovery observations or outcomes are inferred.

### Native and bridge

Native input is exactly a workbench.contracts.Capture JSON object with explicit
source checkout-b1, window, receipts and ends. Use the example exporter for the
full shape. All native samples must be visible, with whole nonnegative clock
milliseconds within the exact integer range of binary64. Samples need trace,
explicit outcome, positive duration, ordered seen and received times and
consistent logs. The gateway ingress must wait for the measured child. Tasks
need counter agreement, query, flush, wait, resolver attempts, barrier and
commit evidence. Blocking waits require a matching foreign scheduled lease.
Producer and consumer sequences start at one and match service high-water marks.
The adapter rejects missing, conflicting and discontinuous evidence before
verification. The evaluator separately exercises degraded typed synthetic windows.
Complete captures can still be withheld for confounding or inadequate witnesses.
The five mechanisms are query, resolver, retry, journal and holder.

The sidecar is a strict object with version checkout-bridge-1, clock unix, unit
ms, cutoff_ms equal to the native cutoff, export_sha256 over the exact OTLP
bytes, a full capture and bindings containing ref, traceId and spanId. Match
every span once, with a bijection of trace identities, matching names, parents,
explicit OK status and exact Unix millisecond boundaries after scaling to ns.
No dropped data, duplicates, auxiliary events or links in this narrow bridge.
A different file, clock, cutoff, identity, missing receipt or extra record
fails the whole join. There is no nearest-time matching or automatic slicing.
Producer declarations and digests cannot authenticate the source.

### Privacy and reproducibility

The envelope has bundle and checksum. Version traceweld-bundle-1 separates
source byte SHA-256, optional sidecar SHA-256, declared origin and adapter
from content_sha256 over canonical masked facts. Compare normalized facts,
quality, timing, report and selection at the same mode. Exclude file identity,
provenance and run timing from semantic comparisons. Original free text,
paths, status messages, event names and arbitrary attributes are excluded.
Only gateway, inventory, payments and demo-shop, and operations reserve,
commit, compact, checkout and catalog display verbatim. Other names and IDs
use deterministic domain-tagged 96-bit digest tokens. These remain linkable
and low-entropy names can be guessed. Exact clocks and B1 measurements may be
sensitive. Keep even masked exports local. No anonymization guarantee.

The writer uses a private temporary file in the destination directory, fsync
and a non-overwriting hard link. Use a filesystem that supports local hard
links. Reads check the checksum and reconstruct derived fields from validated
facts. Recomputed checksums cannot legitimize a changed finding. An actor able
to replace the underlying evidence could also replace the checksum. Reimport
the retained original to dispute the observations. The browser receives only
the selected envelope with no-store. No evidence is persisted by the UI.

## Evaluation results

See [the v1 protocol](evaluation-v1.md) for scoring rules and independent
review. Reproduce with one command from the synced project root, using a new
file each time.

```sh
.venv/bin/python -m traceweld.offline evaluate --out /tmp/tw-results.json
```

The manifest is traceweld/evaluation/manifest-v1.json. Every lane has three
baseline requests. Each character schedules a request. A dash is ordinary
work. q, j, d, r and h add query, flush, resolution, backoff and owner delay.
b adds both query and flush. u adds hidden self time. The generator appends
three recovery requests except for the open lane. Expected tuples specify
lane, zero-based affected request positions in the episode and mechanism.
Only the capture crosses into inference. The pair of hidden causes shares one
exact capture and one group. The comparator uses only ingress duration.

Screened 242 exposed simulator captures and 14 manually scheduled captures.
Zero exact, structural or group collisions across the two splits. The structural
fingerprint abstracts IDs, names, numeric jitter and phase magnitudes to sorted
per-operation request sequences with baseline membership, join, wait, attempt,
timer, symptom, commit and owner indicators. This check can miss conceptual
overlap. No claim of blindness or independence. The two OTLP-only cases use
separate tree and fork observations. No historical experiment was reconstructed.

| Measure | Deterministic | Experimental filter | Combined |
| --- | ---: | ---: | ---: |
| Whole-window match | 14/14 | 14/14 | 14/14 |
| Exact positive episode sets | 6/6 | 6/6 | 6/6 |
| False claims / controls | 0/8 | 0/8 | 0/8 |
| Correct withholding | 8/8 | 8/8 | 8/8 |
| Healthy / insufficient correct | 1/1, 7/7 | 1/1, 7/7 | 1/1, 7/7 |
| Coverage | 6/14 | 6/14 | 6/14 |
| Selective error / missed positives | 0/6, 0/6 | 0/6, 0/6 | 0/6, 0/6 |
| Reference integrity in claiming windows | 6/6 | 6/6 | 6/6 |
| Proposals / unaccepted | 18 / 8 | 12 / 2 | 18 / 8 |
| Median inference ms | 0.591 | 0.564 | 0.562 |

Delay detection matched 14/14 for each proposer and the timing alarm, whose
median was 0.0027 ms. Observable structure and timing matched 2/2, median
0.319 ms. In total 58 case rows passed. Raw results include evidence references,
outcomes, source fingerprints, timing, group counts, Wilson bounds and exclusions.
Across 13 development groups whole-window success was 13/13 (descriptive 95%
interval 77.2–100%). Positive success was 6/6 groups (61.0–100%). False claims
on controls were 0/7 groups (0–35.4%). These small samples leave substantial
uncertainty. No mode promotion is warranted.

## Qualification record

The local run used macOS 27.3 arm64 on Apple M2, CPython 3.12.16, uv 0.13.14,
Node 26.15.0 and pnpm 11.25.0. No new dependency, lock, license or notice
changes. No network provider, database, Docker, paid job or publication.
dev-storage reported 49.21 GB free before setup, under the 80 GB warning level.

```sh
unset UV_PROJECT_ENVIRONMENT OPENAI_API_KEY NEXT_PUBLIC_BASE_PATH
export NEXT_TELEMETRY_DISABLED=1
export TW_BUILD_REVISION="$(cat REVISION)"
(cd apps/web && pnpm install --offline --frozen-lockfile --ignore-scripts && pnpm typecheck && pnpm build)
.venv/bin/python -m pytest -q
uvx --offline ruff@0.17.8 check tests traceweld/offline traceweld/evaluation traceweld/workbench/__main__.py
uvx --offline ruff@0.17.8 format --line-length 106 --check tests traceweld/offline traceweld/evaluation traceweld/workbench/__main__.py
# Supplemental mypy 2.5.0 from the existing local tool installation
../../.venv/bin/mypy --python-executable .venv/bin/python traceweld
git diff --check
D=.local/phase-1
sh tests/examples.sh "$D"
export TW_CHROMIUM="$HOME/Library/Caches/ms-playwright/chromium_headless_shell-1259/chrome-headless-shell-mac-arm64/chrome-headless-shell"
node tests/browser.mjs "$D"
PYTHONPATH=. .venv/bin/python tests/benchmark.py "$D"
.venv/bin/python -m traceweld.workbench --bundle "$D/instrumented.bundle.json"
```

The last command starts the interactive workstation. Open
[the evidence route](http://127.0.0.1:4172/evidence/) and stop with Control-C.
Omit --bundle for the original synthetic-only experience. Reproduction on a
different checkout needs a fresh D. For mypy substitute an installed 2.5.0
binary. Unset TW_CHROMIUM when the default Playwright browser is installed.
The web input digest can be verified before staging with the following command.

```sh
(git ls-files apps/web; git ls-files --others --exclude-standard apps/web) | LC_ALL=C sort -u | xargs shasum -a256 | shasum -a256 | cut -c1-40
```

| Check | Result |
| --- | --- |
| pytest | 81 passed. One Starlette warning about the existing httpx TestClient adapter. |
| mypy | All 29 Python source files passed. |
| Ruff | Lint and format passed on 17 changed Python files. |
| pnpm | TypeScript and static Next webpack build passed. |
| Chromium | 160.0.8195.19, cached headless build 1259. Default 1260 was absent. Three examples passed. |
| CLI | Four exports imported, inspected and replayed. Native alternate modes passed. No overwrite. |
| Offline web checks | Loopback redirect, masked export byte equality, synthetic switching, 390 px width, empty local/session storage, IndexedDB and Cache Storage, no outside requests. |

Local evidence under .local/phase-1 includes instrumented.bundle.json,
incomplete.bundle.json, native.bundle.json, bridge.bundle.json,
development.results.json and benchmark.json. Raw files there are generated
examples only. None belong in Git. The fixtures live in offline/examples.py,
evaluation/manifest-v1.json and tests/fixtures/replay-v1.json.

### Sequential microbenchmarks

Median wall time in milliseconds, one local run. Cold starts are separate
Python processes invoking inspect with stdout discarded. Filesystem caches
were allowed to remain warm. Warm inspection includes validation, recomputation
and serialization from memory. Import includes normalization and encoding
without filesystem publication. No server or concurrent load during sampling.

| Path | Repetitions | Two-span demo | 32-record checkout |
| --- | ---: | ---: | ---: |
| Cold CLI inspect | 5 | 175.990 | 181.794 |
| Warm inspect | 50 | 0.141 | 3.846 |
| Warm import | 50 | 0.138 | 4.272 |

Synthetic render of deterministic index 2 took 1.758 ms median uncached
(50 calls) and about 0.0001 ms for a cached lookup (500 calls). HTTP transport
is excluded. No inference about maximum capacity or deployment latency follows.

## Phase 2 checklist and open decisions

- [x] Preserve the default replay route, evidence levels and versioned file boundary.
- [x] Exercise a read-only web integration with deterministic fixtures and real timed operations.
- [x] Keep historical evidence separate and record development exposure and uncertainty.
- [ ] Decide which additional OTLP value types, multi-file limits and trusted producer clocks are needed.
- [ ] Review linkable pseudonyms and exact timestamp exposure before any external sharing.
- [ ] Exercise permitted independent exporter samples and additional browsers before claiming compatibility.
- [ ] Arrange independent scenario authoring and review under the v1 protocol before reconsidering ML.
- [ ] Separately authorize release packaging, version updates and any publication.

Phase 2 can build on the file and API contracts locally. This work does not
qualify operational diagnosis, release rights or production reliability.
