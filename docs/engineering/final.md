# Initial offline workstation qualification · 0.2.0

Historical record for the first candidate. See the [corrective review](corrective.md)
for the subsequent compatibility decision and adjudication.

**Initial decision at the time of review — hold publication.** See the [subsequent release](release-0.2.0.md).
This was an engineering candidate for review on Apple
silicon macOS. Evidence is local and self-reviewed. There is no independent
diagnostic result, external distribution, speedup claim or ML advantage.

## Evidence paths

```text
18 public examples → simulator → 54 immutable replay results → static workstation
                                            └→ pinned read-only preview
single local file → byte and shape checks → mask → reproducible facts
  OTLP spans → integer interval union → observations and capture limitations
  B1 or exact bridge → continuity and clocks → proposals → receipt verifier
  bundle → validate checksum → rebuild from facts → compare entire decision
                          ↓
                 in-memory inspector → summary or local reproducible export
```

[Quickstart](../../README.md) · [formats and limits](phase-1.md) ·
[90-second tour, build and recovery](phase-2.md) · [v1](evaluation-v1.md)
· [new challenge and external kit](challenge-v2.md) · [release notes](../../NOTES.md)

Use the deterministic default. An accepted mechanism needs two trace
identities, a matching episode, measured phase and elapsed excess of at
least 150 ms and other phase excesses at most 10 ms in isolated witnesses.
The proposal threshold is 100 ms. Global issues withhold all claims. A
complete window can still be ambiguous. The legacy hierarchy is descriptive.
The 0.5 experimental filter changes candidate membership. Combined mode
orders the entire pool. Scores have no probability interpretation.

## Checks and findings

* The public baseline and Phase 1 and 2 trees were reconstructed separately.
  Both previous deliveries passed their original pin. The [public verifier](https://github.com/orivstelq/Traceweld/blob/c5900e6024ca06b57901b621b75619d37a4c8da6/traceweld/workbench/verify.py)
  and frozen oracles were preserved. Run tests/test_freeze.py for wire bytes,
  semantic hashes, family 21 and two fresh hash seeds. The 54-entry cache is
  for synthetic data only. No local import enters it.
* Run tests/comparison.py with PYTHONPATH=. and a new output directory.
  Ten families times 22 patterns gave 220 paired inputs and 660 reports.
  Proposal sequences differed in 86 windows. The filter removed proposals in
  50 and retained proposal order changed in 36. One window contained a tie.
  No duplicate keys or upstream absences. Abstention records differed in
  50, including the additional MISSING_PROPOSAL in gap and conflict. Accepted
  claims including bindings differed in zero. See each window's ordered
  proposals, membership, dropped candidates, evidence, guidance, snapshot,
  mode and provenance in the command output. Categories can overlap.
* **Integrity failure.** For orphan, scheduled owners were deliberately
  omitted from the input. In verify.py the holder field of a reference was
  appended as support even if missing. Twenty unresolved reports have
  dangling references across deterministic and combined modes. No accepted
  claim, published example or admitted local capture used those references.
  A separate patch requiring owner membership in the observed rows repaired
  the references, left all HTTP payloads unchanged and changed the aggregate
  simulator digest from d4dea5a9e33ce867c3d7eacec0fdf799c61c44f2598d01a1f5c72b7ea96e1497
  to 815af25946595b6e62d03ad7d3a4515d849ed9b8b1bc6fd96c37f7d13923ea62.
  The candidate retains the compatibility behavior pending explicit review
  and a versioned oracle decision. The additional audit fails closed.
* **Challenge failure.** The v1 scorer remains unchanged. Per mode, 6/6
  exact positives plus 8/8 correctly withheld controls give 14/14 decisions.
  Proposal counts were 18, 12 and 18. Six fewer proposals on 18 is 33.3%.
  The 42 mode decisions, 14 timing checks and two observation cases total 58.
  In v2 two invalid clocks were rejected before inference and all ten valid
  inputs ran in all modes. Each mode had 9/10 exact sets, integrity 10/10,
  missed positives 1/4, coverage 3/10, selective error 0/3, false claims
  0/6, correct withholding 6/6 and timing detection 10/10. Proposal counts
  were 11, 5 and 11. The branches label expected two findings. Its second
  path ends with only one recovery observation. The verifier correctly
  enforces two and withheld both. The expected result remains frozen and
  counts as a miss. A separate positive control supplies the missing
  recovery request. The healthy window has no symptom. Loss, missing timer,
  unresolved final episode and the two identical latent examples are
  insufficient controls. No screened groups were excluded. These cases are
  exposed development examples, including after any subsequent changes.
* [RCAEval](https://github.com/phamquiluan/RCAEval) describes injected service
  faults. [Alibaba cluster data](https://github.com/alibaba/clusterdata) provides
  workload structure. Neither establishes B1 receipt and witness ground truth
  for this decision. No third-party data were imported. The blinded procedure
  in challenge-v2.md requires separate authors, reviewers and escrow.

## Import matrix

| Producer and generation command | Framing and result | Limitations |
| --- | --- | --- |
| Traceweld 0.2.0 example instrumented | One request, 588 bytes, 2 spans and 1 edge | Local manual clock around a controlled sleep |
| Python OpenTelemetry SDK and OTLP proto common 1.46.2, tests/producer.py | One request, 989 bytes, 2 spans and 1 edge | SDK protobuf message to JSON with integer enums and explicit ID hex conversion |
| JS sdk-trace-base 2.0.1, otlp-transformer 0.200.0, tests/producer.cjs | One request, 1,165 bytes, 2 spans and 1 edge | Local in-memory exporter and official JSON serializer |
| Traceweld native and bridge examples | Explicit B1 or verified one-to-one sidecar, accepted example | Up to 96 visible records, six ends, two attempts and five phase kinds |
| Boundary fixtures | Exact 1 ns offsets, clipped overlapping children and missing parents | Conformance examples only |

Sizes are from one local run. The two SDKs use separate serializers. All
three timed traces stayed observational through CLI import, browser display,
export and re-import. Use isolated tools outside the runtime. With a fresh
temporary folder and an empty destination D, set ROOT to the public source
directory and run the following from there. The JS SDK version is a historical
test fixture only. It is deprecated and excluded from the runtime.

```sh
ROOT="$PWD"
T=$(mktemp -d)
uv venv --python 3.12.16 "$T/otel"
uv pip install --python "$T/otel/bin/python" opentelemetry-sdk==1.46.2 opentelemetry-exporter-otlp-proto-common==1.46.2
"$T/otel/bin/python" tests/producer.py "$D/python.otlp.json"
(cd "$T" && echo '{"private":true}' >package.json && pnpm add --ignore-scripts -E @opentelemetry/api@1.9.0 @opentelemetry/sdk-trace-base@2.0.1 @opentelemetry/otlp-transformer@0.200.0)
NODE_PATH="$T/node_modules" node tests/producer.cjs "$D/js.otlp.json"
sh tests/examples.sh "$D"
for k in python js
do
  .venv/bin/python -m traceweld.offline import "$D/$k.otlp.json" --out "$D/$k.bundle.json"
  .venv/bin/python -m traceweld.offline inspect "$D/$k.bundle.json" >/dev/null
  .venv/bin/python -m traceweld.offline replay "$D/$k.bundle.json" >/dev/null
done
node tests/extended.mjs "$D" python js
```

[OTLP](https://opentelemetry.io/docs/specs/otlp/) is broader than this
adapter. One bounded uncompressed JSON request is required. No binary
protobuf, vendor wrappers, console dumps, multi-request batches or
[file exporter streams](https://opentelemetry.io/docs/specs/otel/protocol/file-exporter/).
Only scalar attributes in the Phase 1 allowlist are supported. Clock order
cannot prove receipt order. Trace links have no blocking semantics.
Loss counters, synchronous flags and task joins must now be explicit at
native admission. This prevents defaults from supplying missing evidence.
Rounded fractional native clocks are rejected. The bridge requires exact
hash, clock, cutoff, IDs, status and parent matching. The summary contains
relative timings and references. Only the complete sanitized packet replays.
Keep both private. Localhost assumes a trusted machine. The server holds
a startup file until stopped. Cancel discards the response even if validation
finishes. The tab clears the selection on reset and navigation.

## Local gates and reproduction

Use the README versions, mypy 2.5.0 on PATH or MYPY set to its executable,
Ruff 0.17.8 in the uvx cache, populated caches and the three Playwright
engines. The original release's nine files must be in a separate verified
directory. Run `bash scripts/final.sh "$NEW_DIRECTORY" "$V011_DELIVERY"`.
A nonzero result is expected while the two additional gates remain unresolved.
Inspect checks.txt, each stage log and raw JSON before making a decision.
No missing platform or failed stage is inferred from another passing stage.
The browser harness accepts TW_CHROMIUM, TW_FIREFOX and TW_WEBKIT paths.
The cached Chromium headless shell was 160.0.8195.19. Firefox was 162.0
and Playwright WebKit 27.2. No native Safari, physical phone, browser chrome
zoom, Windows or Linux qualification is claimed.

Reflow includes 320 to 1,920 CSS pixels, 200% CSS zoom and reduced motion.
The matrix records selectors, computed colors, opacity, inactive states,
contrast ratios and screenshots. It checks visible text and selected graphics
with thresholds from [WCAG 2.2](https://www.w3.org/TR/WCAG22/). The
previously incomplete cases involve axis numerals, a baseline overlay,
tree connectors and footnotes. Axis grid lines and gradients also require
visual assessment. Disabled controls are reported separately. Computed
sampling and visual self-review do not replace independent human testing.
See [Playwright guidance](https://playwright.dev/docs/accessibility-testing).

Starlette 1.11.2 emits a deprecation warning from its TestClient import
fallback to httpx 0.29.0. The isolated httpx2 2.18.4 migration trial exercises
the same HTTP suites. Keep the frozen development dependencies until a
separately authorized lock update. No warning was suppressed.

Run measurements separately in an idle window. Use
`python tests/scale.py PHASE2_INPUTS OLD_SOURCE NEW_RESULTS` with the project
interpreter. Supply the preserved Phase 2 files and reconstructed source.
One warmup, four alternating blocks of 25 per small path, four cold process
observations per input, separate allocation tracing and process high-water
RSS. The JSON records raw perf_counter_ns samples, median, nearest-rank p95,
range and population deviation. The 1,024-span rows use ten observations.
Treat their tails as exploratory. tests/extended.mjs measures browser timing
and post-clear heap separately. No user study or production SLA.

## Static preview and operations

From the complete checkout, build the separate site with
`.venv/bin/python scripts/preview.py "$NEW_SITE"`. Serve only the generated
directory with `.venv/bin/python -m http.server 4188 --bind 127.0.0.1 --directory "$NEW_SITE"`
and visit [the local preview](http://127.0.0.1:4188/traceweld/).
The asset manifest hashes the recordings and the static build pins that
manifest. There is no upload interface or backend. The template, preview
builder and website tests are separate from the workstation delivery.
At this review the public website advertised the verified v0.1.1 delivery.

Keep the [rollout and rollback procedure](phase-2.md) and the detached
delivery record. The launcher must reject a missing file as well as an
altered file, extra file, wrong pin and changed companion. Archives fix
member times to the ZIP epoch, following the rationale for
[reproducible timestamps](https://reproducible-builds.org/docs/source-date-epoch/).
No publisher authentication or attestation is implied.

The workflow-only bootstrap needs separate review on the default branch for
[manual dispatch](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).
Check runner eligibility before authorizing any job. Compare event, target
commit, tree, logs and skipped steps. Repeat on any changed merge revision.
Only after authorization and resolution of all release holds, verify that
v0.2.0 remains free, rebuild twice from the exact release commit and review
the nine draft files. If using [attestations](https://docs.github.com/en/actions/concepts/security/artifact-attestations),
verify the distributed bytes. After publication re-download the uploaded
files, verify the independent pin, repeat smoke and rollback checks, and
only then promote and check the site. On mismatch stop promotion, leave
stable links and previous installation intact and investigate the exact
revision. Never replace released files or tags.
