# AP107 — controlled feature ablation, paired by ID and group

Offline bridge only: uses the public `run_embedding_feature_ablation` and
`compare_paired_benchmarks` helpers. No replacement classifier, evaluator framework,
encoder loading, API, real source/gold/split edits or test-set tuning. The callback
only calls the fitted head's `predict` and exports correctness against explicit toy
labels (`toy_A`, `toy_B`, not routing labels).

```bash
.venv/bin/python examples/feature_ablation_paired_offline.py --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP107/example
.venv/bin/python -m pytest tests/test_feature_ablation_paired_example.py tests/test_feature_ablation.py tests/test_benchmark_paired.py
```

The owned synthetic fixture has 24 train IDs / 12 train groups and 12 eval IDs /
4 eval groups (sizes 1, 2, 3, 6). IDs, normalized contents (NFKC, casefold,
whitespace) and groups are disjoint across train/eval. Questions have intentionally
simple alternating toy labels; they are not a sample of real routing tasks.
All rows remain `not_reviewed`. Four-dimensional embeddings are generated once
from SHA-256 of `AP107:<id>`; they do not depend on gold. The existing helper
clones the same default logistic-regression specification for all three variants,
uses seed 107, and fits preprocessing only on train. Fitted weights and feature
dimensions necessarily differ; “same head” means same template/hyperparameters,
not identical learned weights. Sorting IDs before fitting ensures row-order stability.

`outcomes.json` retains ID, group, prediction, toy gold, correctness and null cost
for embedding-only, +manual, and +manual+source. Each comparison joins IDs and
checks group consistency in the existing helper before computing right-minus-left
delta. The source variant remains diagnostic-only. CI uses 1,000 seeded draws of
whole eligible groups, with ID-weighted means and 95% percentile bounds, not
independent row resampling or equal weighting of group means. Paired coverage,
eligible groups, direction and CI are in `comparison.json`; cost/usage are unknown
(`null`), never assumed free.

**Why not subtract marginal accuracies?** On the same complete IDs that subtraction
equals the paired point estimate, but two marginal scalars do not identify paired
covariance or within-group dependence, hence cannot supply this CI. The
`marginal_pitfall` reuses actual predictions on disjoint halves of eval IDs: both
marginal accuracies exist, but the paired delta and CI are null because no common
IDs exist. It is a reporting-population counterexample, not an alternate ablation
or a missing response counted as an error. All actual variants use the full same
eval set. Unknown cost similarly has no eligible pairs and a null CI.

`fixture_sha256` hashes canonical JSON (sorted keys, UTF-8, no ASCII escaping,
compact separators, no NaN) of the complete fixture, including vectors. Artifact
`manifest.json` records byte SHA-256 of fixture, outcomes and comparison files.
The report under the task artifact directory records measured results and hashes.
Only four synthetic eval groups are available: CI is a wiring diagnostic, not
population evidence, statistical significance or real-router quality. This closes
only the offline comparison demonstration, not week07's real-data ablation or
the wider checklist. AP030/AP035/AP095 and train-size AP099 are not rerun or changed.
