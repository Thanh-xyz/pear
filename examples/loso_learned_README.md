# Fitted LOSO — synthetic/offline only (AP137)

Run from the repository root:

```bash
.venv/bin/python -m examples.loso_learned_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP137/example
.venv/bin/python -m pytest tests/test_loso_learned_offline.py tests/test_loso_manifest_example.py tests/test_train_size_learned_example.py
```

The seeded fixture contains 96 invented items, four sources, string IDs,
source-private groups, pairwise groups and one four-source group. The unchanged
`run_loso_ablation` controls splitting/purging. Every fold constructs a new
classifier with three independent fitted StandardScaler/LogisticRegression heads
(reusing the train-size example's toy classifier). Features parse only the toy
x/y/z coordinates in question text; source/ID/group/targets are not predictors.
Targets are invented per-tier correctness booleans, **not routing labels**.

`manifest.json`, `result.json`, and `report.json` record the actual fit/evaluator
inputs, ordered IDs, purged ID complement, helper counts, model parameters and
fingerprint, probabilities, seed and SHA-256 hashes. Default folds have 40 fit,
24 evaluation, and 32 purged rows. Counts and source/group isolation are checked.
Accuracy uses each independent head's probability >= 0.5; ROC AUC uses its raw
probabilities. A one-class evaluation yields JSON null AUC with a reason.
JSON serialization forbids NaN. APGR is intentionally null: this fixture has no
cost assumptions. Usage/prices remain null, not fake measured zeroes.

Tests write into isolated pytest temporary artifact directories and recompute
metrics. A held-out-label intervention must preserve that fold's fitted model
and predictions, **not its accuracy**; changing training targets must change
predictions. The example is deterministic for a given seed/library environment;
bit-identical floating-point output across sklearn/platform versions is not promised.

This closes only the implementation/illustration subtask for week 7. Perfect toy
metrics, if observed, do not demonstrate real cross-source generalization or
exclude source memorization on real data. AP053 membership auditing and AP111's
notebook remain separate; the real-data LOSO experiment stays open. No APIs,
model downloads, project labels, split/gold edits, or threshold tuning occur.
