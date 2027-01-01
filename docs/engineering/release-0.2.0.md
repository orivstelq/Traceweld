# Traceweld 0.2.0 release record

[Stable release and nine assets](https://github.com/orivstelq/Traceweld/releases/tag/v0.2.0) · [Website](https://traceweld.sidbajoji.dev/) · [Recorded demonstration](https://traceweld.sidbajoji.dev/traceweld/evidence/)

The tag identifies the [merge of PR #3](https://github.com/orivstelq/Traceweld/pull/3).
Use that tag to rebuild this release. Subsequent documentation and static
site changes on main are outside the approved distribution. The tag and
uploaded files retain the candidate's original review documents and
manifest scope. The release notes supersede their publication status.

| Identity | Value |
| --- | --- |
| Commit | `a5730139c35e07a7825858b7d967e8d1576be0f4` |
| Tree shared with the reviewed candidate | `2e9d93e25c895fbed667c7f308831f73dac02017` |
| Web revision | `4c825c37d382a61fbcf7a01ee592c47dd7f41c18` |
| SHA-256 of SHA256SUMS | `e9affcda997e305479a8d99bd8583c4f1b6329f344129e35e53044a2d6817e11` |

## Engineering checks

The [merge qualification](https://github.com/orivstelq/Traceweld/actions/runs/53078054001)
checked the exact SHA, tree and runner architecture. The [Ubuntu 24.04 x86-64](https://github.com/orivstelq/Traceweld/actions/runs/53078054001/job/164360979017)
and [macOS 15 arm64](https://github.com/orivstelq/Traceweld/actions/runs/53078054001/job/164360978745)
jobs each built twice. Three local builds from two clean checkouts on
Apple silicon macOS reproduced the approved nine files, with 121 source
and 90 workstation ZIP entries. The uploaded source archive is allowlisted.
GitHub's automatically generated archives have different membership.

The checks covered 227 Python tests, 23 web contracts, all 54 frozen
HTTP responses, 660 simulator reports, 58 original evaluation cases,
installation, reinstall and five launcher mismatch conditions. Local
checks also covered real Python and JavaScript OpenTelemetry SDK exports,
Node-free startup and rollback to the preserved v0.1.1 delivery. One
Starlette TestClient deprecation warning remains in the frozen test stack.

Chromium, Firefox and Playwright WebKit exercised keyboard navigation,
themes, responsive layouts, witness selection, contradiction inspection
and the three-case tour. All 106 contrast follow-ups from 15 incomplete
scans were matched and checked individually. Automated tests and computed
colors cannot establish formal accessibility conformance. Independent
assistive technology testing, Windows, native Safari and physical phones
remain unverified.

## What the evidence supports

[The corrective analysis](corrective.md) documents the 80 removed absent
owner citations across 20 withheld reports. No accepted claim changed.
Every mode matched 9/10 original challenge decisions. Sensitivity was 3/4,
with 3/3 sufficiently observed positives and 6/6 correct control withholds.
One affected operation lacked the required second recovery observation.
The separate evidence-conditioned score was 10/10 on the same predictions.
These development cases are self-authored. Independent scientific validation
is outstanding. No ML accuracy superiority was demonstrated. The deterministic
proposer remains the default.

## Measurements

The corrected tree and the earlier candidate ran on a shared Apple M2
with 8 GiB RAM. The low-priority serial benchmark used identical generated
inputs, one warmup per block, four alternating blocks of 25 timings per
small operation, a monotonic nanosecond timer and nearest-rank percentiles.
Background processes remained present. Fresh processes and allocation
measurements ran separately.

| Input and operation | Median ms | p95 ms |
| --- | ---: | ---: |
| 588-byte OTLP JSON import | 0.146 | 0.178 |
| 22,075-byte checkout import | 4.554 | 5.232 |
| Checkout verification | 0.722 | 0.803 |
| Uncached synthetic replay | 1.794 | 2.039 |

See [the original method and limitations](final.md). These observations
do not predict production latency or incident response time.

## Installation and rollback

Use the [verified instructions](../../README.md#install-the-workstation).
Checksums detect drift when compared with a trusted pin. Keep the previous
[stable installation](https://github.com/orivstelq/Traceweld/releases/tag/v0.1.1)
intact. Stop the new process before starting the prior launcher on the
same port. Use the earlier delivery's own pin, environment and files.
No data migration is required.

The site uses only prerecorded synthetic data. Build from a clean main
checkout with the dependencies described in [Phase 2](phase-2.md).
Run `.venv/bin/python scripts/preview.py NEW_DIRECTORY` and serve that
directory on loopback. Test the root and the /traceweld/ subpath with
`node tests/preview.mjs BASE_URL RESULTS_DIRECTORY NEW_DIRECTORY`. Use a
trailing slash on the base URL and an existing empty results directory.
The test checks the served recording digests against local files and all
54 responses against the workstation. Deploy only the generated directory.
