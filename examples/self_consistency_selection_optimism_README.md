# AP522 — Synthetic k/min_votes selection optimism (offline only)

Run from the repository root:

```bash
.venv/bin/python -m examples.self_consistency_selection_optimism_offline
.venv/bin/python -m pytest tests/test_self_consistency_selection_optimism_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/self_consistency_selection_optimism_offline.ipynb
```

The [notebook](../notebooks/self_consistency_selection_optimism_offline.ipynb)
imports the example, which calls the **unchanged**
`src.routers.cascade.run_self_consistency_cascade` and existing trace diagnostics.
There is no model client, network call, real validation/test label, or production
threshold change. The newly created files are deliverables, not missing inputs.

## Frozen experiment contract

- Seed 522, two independent NumPy SeedSequence child streams; **12 selection**
  and **240 confirmation** question groups. One question per group; disjoint
  question/group IDs across panels. All manually inspected samples remain
  `not_reviewed`.
- Identical synthetic generating mechanism in both panels: each tier has five
  categorical answer draws, P(correct) = .58/.68/.78 at local/flash/pro;
  incorrect identities are uniform over `10`, `20`, `30`; gold is `42`.
  These are fixture assumptions, not estimated model qualities or vote confidence.
- Ordered candidates: `(1,1), (3,2), (3,3), (5,3), (5,5)`; a small illustrative
  search space, not all possible policies. Fixed baseline `(3,2)`.
- Selection objective: highest final accuracy over **all selection questions**;
  ties use fewer total generator calls, then frozen candidate order.
  Accuracy-first is pedagogical, not a production budget objective.
- Every policy uses the same question/tier tape prefixes for paired comparisons;
  each replay starts fresh. Real routing consumes whole k-sized tier batches,
  including escalation and terminal Pro fallback; there is no early stopping.
- Freeze policy and hash its selection-only lock **before** confirmation replay.
  Replay only locked winner and fixed baseline on confirmation. Never select the
  better confirmation result; any follow-up tuning requires new untouched data.

## Reading the output

`summary` labels each row synthetic and reports k, min_votes, n_questions,
n_groups, n_correct, accuracy, consensus-accepted count/coverage, total calls,
calls/question, and mean cumulative serial latency (seconds/question).
Coverage means **terminal consensus at any tier / all panel questions**;
Pro fallback is not consensus acceptance, but its answer still contributes to
final accuracy. Thus accuracy and acceptance coverage are distinct. All missing
costs are unknown; no dollar cost is asserted. Latencies 1/2/4 seconds per call
are **invented generator metadata**, accumulated by the real cascade; not wall
clock, network measurements, parallel execution latency, or a speed benchmark.

The figure compares the **same selected policy** reported on its selection panel
(the naive estimate) versus independent confirmation. The fixed `(3,2)` baseline
is visible in the table. A positive observed gap is a reproducible witness, not
a theorem about every seed and not a pure causal estimate of selection bias:
finite independent-panel variability also contributes. No confidence interval,
significance claim, or calibrated probability of correctness is inferred from
majority agreement. One deliberately small synthetic selection panel cannot
establish production quality or close week04's real validation/router checklist.

Tests mutate confirmation gold and all confirmation tapes while preserving the
selection fixture; the selected policy and selection-only lock must not change.
They also reject passing confirmation metrics into the selector, check tie
breaking, group disjointness, deterministic replay, fallback/coverage and call
accounting, and execute the real cascade through the imported helper.
