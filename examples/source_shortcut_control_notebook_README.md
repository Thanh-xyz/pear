# AP290 — source shortcut negative-control notebook

Open [`../notebooks/source_shortcut_control_offline.ipynb`](../notebooks/source_shortcut_control_offline.ipynb).
Run from the repo root, offline:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/source_shortcut_control_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_source_shortcut_control_notebook.py tests/test_source_shortcut_control_offline.py
git diff --check
```

## Shared logic, not a new experiment

The notebook calls `examples.source_shortcut_control_offline.run_example` exactly
once (AP165 harness → `eval.feature_ablation`). No dataset, feature-ablation rule,
gold, routing label, scaler or source-vocabulary change. Three real logistic
regressions each fit once on 24 synthetic train rows; the 8 eval IDs, questions,
groups, targets, vectors and order stay fixed. Only the seen-source one-hot block
is permuted after fit. The state hash is same-runtime pickle evidence, not a
cross-version fingerprint. See [harness contract](source_shortcut_control_README.md).

The interface shows all three variants, before/after ID membership and source
donors, seed, fixture/state/non-source-eval hashes, paired changes by source,
before/after accuracy and signed delta. The plot uses percent / percentage points
with **8 eval IDs per variant**. Source-group denominators are 4; 24 paired rows
means 3 variants × 8 IDs, not 24 independent eval items. Signed delta bars start
at zero and extend down for decreases; the accuracy panel starts at zero.

`filter_cached` accepts variant, before/after source and changed flag. `None`
selects all, unknown values return schema-preserving empty views. It copies
cached pairs and never invokes fit or the harness. Samples are capped at 8 rows
and default to `not_reviewed`; changing selectors is not independent review.
Full-eval metrics do not recompute on a filtered denominator. Run All is a new
experiment; rerunning just the view is not.

## Regression and expected measured toy result

Regression executes every notebook source cell in a **new kernel**, blocks
socket connections/DNS and real backend imports before harness import, and
compares paired DataFrame and report to a direct harness run. Independent spies
observe exactly three logistic fits (24 train rows each), one scaler fit (24
rows), and one notebook harness invocation, including after 240 filter
combinations. Tests check prediction deltas, same eval content, frozen matrices,
state/hash equality, table denominators and plotted bar values. Saved notebook
outputs are also required; no real model inference or downloads are involved.

Default toy result: embedding and +manual each change **0/8** predictions,
accuracy **0.5 → 0.5**; +source changes **8/8**, accuracy **1.0 → 0.0**,
delta **−1.0** (−100 percentage points). Synthetic target semantics intentionally
correlate only with source. Usage and cost remain null / unknown.

## Week07 mapping and acceptance boundary

- `docs/templates/weeks/week07.md:25`: supplies an inspectable offline
  embedding / +manual / +source negative-control interface with shared heads.
- `docs/templates/weeks/week07.md:28`: demonstrates a method to expose source
  sensitivity without refitting or changing question content, **not** that the
  real router memorizes source.
- Closes only the **offline negative-control UI sub-item**. Real-data ablation,
  real-router source memorization and the overall week07 checkboxes remain open;
  coordinator owns any tracking updates.
- A bijection of **seen eval sources** is neither AP266 unseen-source evaluation
  nor AP277 group-purged LOSO. No policy/threshold selection or generalization
  conclusion follows from this deliberately adversarial synthetic fixture.
