# Development challenge v2

Freeze tests/challenge.py, tests/interventions.json and this protocol before
predicting. The implementer has seen v1, code, thresholds and demos. The
second generator directly constructs a separate schedule of interleaved
operations with four baseline requests per path. No new fit, independence
or statistical interval. The intervention file contains public development
expectations. Never use it for blinded qualification.

In each path q increases query time, j journal, r retry, u uninstrumented
self time and a dot is nominal. Each expected set lists the zero-based path,
post-onset request indices and mechanism. All claims require exact episode
sets and v1 evidence integrity. Controls require an empty set with the
specified reason. The delay alarm checks only whether an ingress reached
150 ms. Clock and deadline violations must be rejected by schema admission,
and are counted separately. Screening uses the v1 exact and structural
fingerprints over all familiar families and v1 cases. Quarantine collisions,
except for the declared identical-observation latent pair in one group.
Disclose all exclusions. Any mismatch, missing result, unsupported claim,
unexplained collision or integrity failure fails qualification. No partial
credit. Report per-mode counts with denominator, null for unavailable
ratios, and monotonic inference cost. Never infer a speedup from proposal
counts. The unit is one window. Groups combine generator, topology,
intervention and template. Retain any first failure as development evidence.

## External review kit

Use the public Capture schema and receipt contract in phase-1.md. Generate
a JSON Schema with the schema command. Independent authors should declare
all prior exposure. Have a separate custodian assign opaque names, record
interventions, escrow labels and complete file digests, freeze whole groups
and screen candidate inputs against every exposed fingerprint before use.
Use synthetic identifiers only. Store new inputs and labels outside the
repository. The blind command accepts a directory of Capture JSON files
without labels. It validates each file, freezes the full predictions for
all modes and prints the SHA-256 of the output. Record this digest, candidate
tree, interpreter and scorer digests with the reviewer before unsealing.
Reject incomplete transfers. A second reviewer adjudicates disagreements
using the receipts and original interventions. The score command checks the
prediction pin and exact labels against the original inputs. Never rerun on
the same group to claim independent gains. Release results only with permission.

```sh
export PYTHONPATH=.
.venv/bin/python tests/challenge.py schema
.venv/bin/python tests/challenge.py run "$D/new-panel"
.venv/bin/python tests/challenge.py blind "$INPUTS" "$D/frozen.json"
.venv/bin/python tests/challenge.py score "$INPUTS" "$D/frozen.json" "$PIN" "$LABELS"
```

Labels are a JSON object keyed by opaque filename stem. Each value has
claims as a list of [operation, sorted task IDs, mechanism], reason as a
required abstention code or null, and delay as a boolean. Use full operation
names including service. Neither directory nor filename enters inference.
