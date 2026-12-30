# Traceweld 0.1.1 · Synthetic investigation workstation

The local workstation includes typed telemetry, trace and receipt inspection,
concurrent contributions, episode boundaries, explicit abstention and JSON export.
Phase rules are the default. ML ranking is experimental.

> Traceweld is an independently developed software engineering workbench for synthetic incident investigations. Reported diagnostic results come from synthetic engineering development fixtures with recurring templates. Independent scientific and diagnostic research qualification remains pending. The experimental lightweight ML filter showed no improvement in final diagnostic accuracy over the deterministic path in this comparison. The operational diagnostic worker is outside this release.

## How the development comparison was made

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

## Installation and limitations

Follow README.md for checksum verification and installation. Tested locally on
Apple silicon macOS with Python 3.12, Chromium, Chrome, Firefox and WebKit.
No Safari, mobile hardware or other OS qualification. No external telemetry,
live provider, automatic remediation or production reliability claim.
The source and workstation ZIPs have the same root name. Extract separately.
See LICENSE, NOTICE and notices/ for distribution terms.
