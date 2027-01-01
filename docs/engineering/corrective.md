# Corrective review of 0.2.0

This record supplements the [first qualification](final.md) of tree
`c76d311087b2a1ceaf83deee40a671b995b6ccfc`. Both failures remain in the
historical record. See the [release record](release-0.2.0.md) for the published revision.

## Citation compatibility

The simulator's orphan control preserves a holder identifier on the task
receipt but deliberately omits the scheduled observation. The measurement
layer already flags the omission. The verifier used to copy the identifier
into supporting evidence unconditionally. It now requires an observation
in the admitted window. The raw receipt, missing-telemetry reason, contrary
records, residual symptoms and next measurement remain available. A recorded
owner with a conflicting lease still has a source and still blocks acceptance.

Run `python -m pytest tests/test_freeze.py tests/test_corrective.py` in
the source environment. The replay-v1 fixture remains unchanged. The
replay-v2 manifest in tests/fixtures records each full report hash before and
after, its JSON pointer and the deleted zero-based positions and identifiers.
The test checks the corrected matrix directly. To verify the older matrix
it reinserts only those enumerated identifiers into detached JSON copies,
after checking them against missing holders in the input. The copies never
enter the verifier or a user-facing report.

| Baseline | SHA-256 over all 660 reports and decision summaries |
| --- | --- |
| replay-v1 | `d4dea5a9e33ce867c3d7eacec0fdf799c61c44f2598d01a1f5c72b7ea96e1497` |
| replay-v2 | `815af25946595b6e62d03ad7d3a4515d849ed9b8b1bc6fd96c37f7d13923ea62` |

A direct comparison of both trees found 640 identical reports. For families
0 through 9 in deterministic and combined mode, only the withheld orphan
report changed. Positions 2, 13, 16 and 19 in the first unresolved support
list accounted for all 80 removals. All accepted decisions, all other fields
and all 54 HTTP responses were unchanged. The comparison command continues
to reject any unresolved evidence reference outside its capture.

## Adjudicated challenge v3

The [v2 protocol](challenge-v2.md), intervention file and scorer remain
frozen. The two injected mechanisms in branches are real within the
simulation. Query runs at indices 0 and 1, then has three nominal requests.
Journal runs at indices 2 and 3 and has one nominal request. The other
paths cannot supply a second comparable observation. The verifier requires
two consecutive recoveries per affected operation and withholds the whole
window when a boundary is uncertain. The original expectation conflated
injected truth with permission to issue a finding. The positive is
insufficiently observed. The implementation correctly withholds it.

Run `PYTHONPATH=. .venv/bin/python tests/adjudicated.py NEW_DIRECTORY`.
This preserves v2's nonzero exit and logs in a separate subdirectory.
The v3 gate checks the historical screening, every prediction and every
case score against pinned hashes, excluding only timings. The challenge-v3
fixture specifies a separate decision target for the insufficient case.
The scorer derives nominal tails from the schedules and requires the exact
original reasons. All modes report boundary uncertainty and unexplained
symptoms. The learned filter also dropped both proposals, so it must report
MISSING_PROPOSAL. The first v3 test incorrectly assumed identical reason
lists and failed on that extra diagnostic. The original output determined
the mode-specific check. All remaining expectations are unchanged.

| Measure per mode | Windows |
| --- | --- |
| Original exact sets | 9/10 |
| Incident sensitivity on injected positives | 3/4 |
| Exact positive sets with sufficient recovery | 3/3 |
| Evidence-conditioned decisions, including withholding branches | 10/10 |
| Correct control withholds | 6/6 |
| Nonempty decisions and errors on them | 3/10 and 0/3 |
| Timing alarm agreement and evidence integrity | 10/10 each |
| Invalid inputs rejected separately | 2/2 |

Proposal counts are 11 deterministic, 5 learned and 11 combined. Tests vary
the recovery tail from zero to three, isolate paths, separate alternating
delays from inseparable co-movement, and check receipt absence and cutoff
admission. Two recoveries resolve a boundary but cannot create a unique
witness. All examples are exposed, self-authored development controls. The
adjudication reuses the same predictions. It adds no independent observations,
measures no generalization and supplies no basis for promoting the filter.
