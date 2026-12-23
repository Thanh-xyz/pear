# AP510 — fixed-family simultaneous accuracy uncertainty (offline)

This prepares the **offline** feature-ablation component of week07:25 and
uncertainty interpretation for week07:24. Real evaluation checklist items remain
open. No real labels, model fit, API, production evaluator, AUC or APGR changes.

Run from repository root:

```bash
.venv/bin/python examples/ablation_simultaneous_intervals_offline.py --output-dir data/processed/audits/AP510-cli
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/ablation_simultaneous_intervals_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_ablation_simultaneous_intervals_offline.py tests/test_ablation_simultaneous_intervals_notebook.py
```

The pandas fixture contains invented boolean correctness outcomes for baseline
and three prespecified variants on identical IDs, with unequal group sizes.
`review_status` defaults to `not_reviewed`; no review or empirical improvement
is implied. All variants are retained in declared order, without a winner.

The estimand is row-weighted accuracy: each row has equal weight. Delta is
variant accuracy minus baseline accuracy, in accuracy fractions (the plot uses
percentage points). Each replicate samples G groups with replacement, retains
all rows and multiplicities, and divides by the **sampled row count**. This is
not equal-group weighting. One shared group draw serves all contrasts, preserving
both pairing and cross-variant dependence.

For each contrast j, the pairwise percentile CI uses bootstrap quantiles
alpha/2 and 1-alpha/2. It is a marginal interval, not a family-level claim.
The simultaneous construction computes M_b = max_j |delta*_bj - delta_hat_j|,
then r = quantile_(1-alpha)(M_b), and reports delta_hat_j ± r for EVERY j.
This is an unstudentized centered-max bootstrap band, not a percentile interval
or Bonferroni correction. Quantiles use linear interpolation. Endpoints are
not clipped. The common radius is calibrated on the specified family; changing
the family changes the target. It need not contain every pairwise percentile CI
because the centering/tails differ. Neither construction promises exact
finite-sample coverage, especially with few clusters; no coverage simulation or
population-level accuracy claim is made. Seed, alpha, resamples, denominator,
group count and canonical fixture SHA-256 are displayed in the notebook/CLI.

Unlike **AP107**, which demonstrates ID pairing and pairwise grouped bootstrap,
AP510 additionally preserves joint dependence across the entire fixed family.
Unlike **AP298/AP303**, this does not study selection optimism or select/confirm
a winner. It is synthetic uncertainty preparation, not held-out acceptance.

Notebook: [offline view](../notebooks/ablation_simultaneous_intervals_offline.ipynb).
The notebook and CLI import the same example module; no audit or evaluation rule
is implemented in notebook cells. Production `eval/` modules remain unchanged.
