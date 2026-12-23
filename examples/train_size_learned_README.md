# Synthetic learned train-size ablation (AP114)

Run offline from the repository root:

```bash
.venv/bin/python -m examples.train_size_learned_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP114
```

Unlike AP050/AP099 membership checks and the `RecordingRouter` example, this
example actually fits three independent sklearn binary logistic-regression heads
at each of 10/25/50/100% of training groups. It reuses the unchanged
`run_train_size_ablation` helper and its existing default AUC/APGR/CPT evaluator.
It does not change notebook 56, production thresholds, gold, labels or splits.

All questions, numeric features and correctness targets are generated locally
with a seed (default 42). There are 20 training groups × 8 rows and 6 evaluation
groups × 8 rows. Every group contains all eight sign patterns with small seeded
jitter, so every training subset has both classes for every head. Features are
three coordinates parsed from question text; IDs, source, split and target columns
never enter prediction. The probabilities are independent correctness estimates,
not a normalized three-class routing distribution. Different sklearn estimators
are fitted at each fraction; no held-out scores are stored as prediction rules.

The helper selects nested seeded group prefixes. Scope checks reject overlapping
IDs, groups and NFKC/casefold/whitespace-normalized questions. Evaluation stays
fixed across all four fits, without tuning or selection based on evaluation.
The default evaluator's fixed illustrative threshold grid is 0..1 in steps of
.05. Cost inputs (0.1/0.4/1.0) are synthetic illustrative units, not real provider
prices, bills or measured costs. Unavailable evaluator metrics stay null in
strict JSON and `unknown` in CSV; API usage and billed cost are unknown/null.

`learned_ablation.json` includes the complete toy fixture, actual fit IDs/groups,
fit-input SHA256, seed, per-head class counts, fitted coefficients/intercepts,
held-out predictions and invariant evaluation IDs/content hash. `metrics.csv` is
the pandas table with train group/row counts and existing evaluator metrics.
Hashes use sorted-key compact UTF-8 JSON with preserved array/row ordering.
The test intervention complements training targets while keeping features and
held-out inputs fixed, proving predictions depend on fitted targets. Tests do
not demand monotonically improving metrics. Exact floating-point outputs may
depend on installed numpy/sklearn versions.

This closes only the offline tooling portion of week07:24. It is a learned
synthetic demonstration, **not** a real-data quality learning curve, evidence of
how many real labels are needed, or a recommendation to collect labels. The real
experiment and notebook analysis/figures remain pending coordinator planning.
