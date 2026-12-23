# AP517 — two different latency quantile estimands (offline)

Run from repository root:

```sh
.venv/bin/python -m examples.chain_paired_quantile_estimands_offline
.venv/bin/python -m pytest tests/test_chain_paired_quantile_estimands_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/chain_paired_quantile_estimands_offline.ipynb
```

The notebook imports the harness; the harness reuses `eval.chain_comparison.compare_chain_logs`
for all production log validation and identity pairing. No common evaluator is modified.
No chain, transport, real log, model, API, pricing or credential is used.

## Estimands and denominators

All values are **assigned synthetic milliseconds**, converted from schema-compatible
`latency_s`. Percentiles use NumPy's `method="linear"`: index h=(n−1)p,
interpolating neighboring sorted values. Eight fixed question IDs form four fixed
unequal groups of sizes 3, 2, 2, 1. Every pair has the same `(split, verbatim ID, mode)`.
Duplicates, incomplete pairs, missing latency, missing groups and multiple scopes
are rejected, not positionally zipped, silently filtered or pooled. Null mode is
not full mode. Extra manifest rows are allowed but validated.

- **Q95(B) − Q95(A)**: difference in marginal request-latency tails on the same
  paired population. C0 vs C2-mix: Q95(A)=1000 ms, Q95(B)=685 ms, difference −315 ms.
- **Q95(B − A)**: upper tail of paired request-level changes: **585 ms** on the
  very same fixture. This is a different question and is not an estimator or CI
  for the first quantity. Negative means reduction only for the quantity named.

C1 and C2 are constant +50 ms and +100 ms synthetic controls relative to C0.
These are not measurements of actual C0/C1/C2/C2-mix implementations, and do not
complete the accuracy, cost/question or Verify evaluation requirements.

## Bootstrap target

Seed 517; 999 draws. Draw G=4 whole groups with replacement. Keep all IDs in each
selected group, retaining repeated-group multiplicity; use exactly the same draw
on both configurations. Each draw **recomputes Q95(B*) and Q95(A*) before subtraction**.
The 95% percentile interval uses linear 2.5% and 97.5% quantiles of those differences.
It does not take Q95 of paired deltas. Unequal group sizes imply variable draw
row counts and ID-weighting within a draw, not equal group-weighted quantiles.
Groups and paired IDs are sorted for seed-stable invariance to input order.
Only four synthetic groups: illustrative resampling, not validated frequentist
coverage or evidence that any real chain is better. No CI is asserted for Q95(B-A).

Notebook outputs include a fixture SHA-256, compact aggregate table and a labeled
figure. Synthetic rows default to `not_reviewed`; no human review is implied.
