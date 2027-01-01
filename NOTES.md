# Traceweld 0.2.0 · release notes

Adds local OTLP timing and dependency inspection, explicit native B1 import,
a strict sidecar bridge via CLI, reproducible masked bundles and a separate
versioned development panel. The workstation adds a linked inspector, zoom,
tabular timing, same-snapshot comparison and a three-case walkthrough.
The original 18 synthetic replays retain their payloads. The new import route
accepts bounded files on loopback only. The operational worker
and private study materials remain outside the distribution.

Use this build for local incident investigation. Interpretability and safety limits
apply even when stream checks pass. No external validation, response-time
study or superiority claim. Keep the previous version and runtime environment
during rollout. The Phase 2 guide describes compatibility and rollback.

## Historical v0.1.1 notes

The following comparison and platform statements are from the previous release.
They were not used to qualify 0.2.0.

### Traceweld 0.1.1 · Synthetic investigation workstation

The local workstation includes typed telemetry, trace and receipt inspection,
concurrent contributions, episode boundaries, explicit abstention and JSON export.
Phase rules are the default. ML ranking is experimental.

> Traceweld is an independently developed software engineering workbench for synthetic incident investigations. Reported diagnostic results come from synthetic engineering development fixtures with recurring templates. Independent scientific and diagnostic research qualification remains pending. The experimental lightweight ML filter showed no improvement in final diagnostic accuracy over the deterministic path in this comparison. The operational diagnostic worker is outside this release.

### How the development comparison was made

Engineers specified outcomes for 22 patterns. The patterns recur across
eight fit configurations and eight disjoint validation configurations
(176 windows per group). Each validation arm used all 96 positive windows
and 80 controls. Positive success required an exact set match including
episode assignment for the new paths. Withholding counted on controls.

The deterministic path matched 96/96 positive sets and withheld findings
on 80/80 controls. The filter reduced rejected proposals from 72/200 to
32/160. Final decisions were unchanged. Earlier rules matched 32/96 and
withheld on 40/80 with fewer observation channels. The change in available
evidence prevents attributing that difference to reasoning alone.

The 18 examples illustrate the workflow. Replaying them cannot reproduce the
full study. The source exposes the simulator's 22 patterns, but excludes the
original schedules, answer keys, scorer and review records. Anyone considering
blind review should disclose prior exposure before accepting an assignment.

### Installation and limitations

Follow README.md for checksum verification and installation. Tested locally on
Apple silicon macOS with Python 3.12, Chromium, Chrome, Firefox and WebKit.
No Safari, mobile hardware or other OS qualification. No external telemetry,
live provider, automatic remediation or production reliability claim.
The source and workstation ZIPs have the same root name. Extract separately.
See LICENSE, NOTICE and notices/ for distribution terms.

## Qualification and compatibility

Native and sidecar admission now require explicit loss counters, task join
semantics and synchronous or asynchronous flags. A decimal clock that rounds
to a whole millisecond cannot pass as exact. Full, valid Phase 1 bundles
retain their schema. The browser cross-checks support sets, witness thresholds,
trace offsets and shared provenance. Keyboard, reflow, contrast and installed
restart checks cover the updated interface.

The release removes four absent owner citations from each of
20 withheld simulator reports. The original challenge still misses one of
four positives per mode. That incident lacks a second recovery observation
on one path, so the separate evidence-based decision is to withhold.
See docs/engineering/corrective.md for both baselines and their limits.

See the [release record](docs/engineering/release-0.2.0.md) for the final pin, hosted runs, supported platforms and evaluation denominators.
