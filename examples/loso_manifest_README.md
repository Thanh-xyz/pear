# LOSO membership manifest — synthetic/offline only

Run from the repository root:

```bash
.venv/bin/python -m examples.loso_manifest_offline --output data/processed/autopilot/20261222-sol2/artifacts/AP053/manifest.json
.venv/bin/python -m pytest tests/test_loso_manifest_example.py tests/test_ablation.py
```

The output directory must already exist. Omit `--output` to print JSON without
writing files. Importing the example does not run the experiment or write output.

The in-memory fixture contains **12 invented rows across four invented sources**.
Each source has a unique group, a group shared with one other source, and a group
shared by all four. No real labels, datasets, API calls, model downloads, learned
router, threshold changes or real split edits are involved.

The example injects a recording fake router and membership-only evaluator into
the existing `eval.ablation.run_loso_ablation` without modifying it. Each of the
four folds records the actual ordered members passed to `fit` and the evaluator,
with string `id`, `group_id` and `source`. `purged` is the complement of these
observed IDs in the input, not a second implementation of the splitting logic.
The original held-out source remains intact. Every fold has **5 train + 3 eval +
4 purged = 12 rows**; no eval source or group appears in train. Fold membership
lists are per-fold observations: summing purges across folds double-counts rows.

The JSON includes the synthetic fixture, helper counts, per-fold
`manifest_sha256`, fixture hash and report hash. Hashes use SHA-256 of UTF-8 JSON
with sorted object keys, compact separators, ordered lists and no NaN. A digest
excludes its own field. Identical ordered inputs produce identical hashes and
file bytes; row reordering is deliberately not normalized. These are membership
and reproducibility hashes, not model performance measures. IDs must be unique
nonempty strings, as must group/source values; custom fixtures must have four
synthetic sources. The example cannot infer whether caller-provided data is real:
do not pass real held-out rows.

**This is not a real LOSO result and does not close the entire week07
cross-source-generalization checkbox.** It only supplies reproducible offline
leakage/membership evidence. Whether a learned router memorizes source identity
remains unmeasured; real approved data, training and evaluation are still pending.
