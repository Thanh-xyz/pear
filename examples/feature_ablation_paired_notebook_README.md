# AP145 — synthetic paired feature-ablation notebook

Open `notebooks/65_feature_ablation_paired_offline.ipynb`. From the repo root:

```sh
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/65_feature_ablation_paired_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_feature_ablation_paired_notebook.py tests/test_feature_ablation_paired_example.py tests/test_feature_ablation_fit_isolation.py
```

This interface imports AP107 `run_example`; it does not reimplement fitting,
preprocessing or bootstrap. All three variants share the helper's cloned
LogisticRegression settings, 24 synthetic train IDs/12 groups and 12 synthetic
eval IDs/4 groups. Seed 107; 1,000 whole-group bootstrap replicates. Source features
are diagnostic only. Membership, per-group row counts, feature dimensions,
fixture hash, paired denominators, metric coverage/exclusions and missing-cost
status are visible. Every row is `not_reviewed`.

Delta is right variant minus embedding-only, in accuracy fractions. The 95% CI is
ID-weighted over metric-complete pairs and resamples entire groups; groups have
unequal sizes 1/2/3/6. This is not an equal-group mean or a per-group confidence
interval. Four toy groups cannot support population-quality claims. Unknown cost
is null, not zero. A separate disjoint-ID example demonstrates why marginal
subtraction is not a paired comparison.

Each Run All uses `src.reporting.new_report_run` for a unique run ID and writes
`report.md`, `paired_accuracy_ci.png`, membership/delta tables and the AP107
fixture/outcomes/comparison/hash manifest inside
`data/processed/autopilot/20261222-sol2/artifacts/AP145/<run-id>/`.
Tests execute code cells with socket connections forbidden and a temporary output
directory, compare results directly with AP107 and inspect saved execution outputs.

**SYNTHETIC ONLY.** No real val/test reads, network, encoder download, model API,
held-out AUC/APGR claim or closure of week07 experimental feature ablation.
