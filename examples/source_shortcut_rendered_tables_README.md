# Source-shortcut rendered-table contract (AP679)

Run from the repository root:

```sh
.venv/bin/python -m pytest tests/test_source_shortcut_rendered_tables.py
```

The test executes `notebooks/source_shortcut_control_offline.ipynb` in a fresh
kernel, discards saved outputs first, and denies socket networking and real model
backends before notebook execution. It never saves the notebook or writes old AP
artifacts. Only the existing synthetic harness runs; no API, label collection,
dataset, gold, split, training logic or shared ablation implementation changes.

Eight actual `text/html` display outputs are parsed using the standard-library
HTML parser. Assertions reconcile metrics, donor membership, transposed provenance,
by-source counts/rates, selection counts and the displayed sample with a payload
captured from that same execution. Joins use variant/eval ID/source keys, not row
positions. A positive control reverses HTML body rows and must still pass.

Accuracy is independently calculated by comparing paired prediction strings with
toy targets, not by trusting the harness correctness flags or metric summaries.
Each variant has 8 eval IDs; all variants together have 24 variant-ID pairs.
Embedding and +manual each change 0/8 predictions (0.5 to 0.5 accuracy);
+source changes 8/8 (1.0 to 0.0). HTML accuracy delta is **after minus before in
fraction units**, hence -1.0, not -100. The existing chart converts this to -100
percentage points. Each source subgroup has 4 eval IDs. The selected sample has
8 pairs, not 24, and remains `not_reviewed`.

Donor IDs must match the runtime's locked permutation exactly, even when another
donor carries the same source value. Eval IDs persist across intervention;
non-source field hashes, fixture hash and runtime fitted-state hashes must match
the displayed provenance. Pickle hashes are same-runtime evidence, not portable
model fingerprints. Mutation controls damage actual HTML: wrong same-source donor,
reversed delta sign, selected count replaced with all-pair count, invariant hash,
sample prediction and by-source count; all must be rejected.

This is **offline synthetic presentation evidence** for week 7's embedding /
+manual / **+source feature ablation** and its source-shortcut question. It does
not establish LOSO generalization, unseen-source robustness, real router source
memorization or real-data effectiveness, and does not close those checklist items.
Existing notebook/helper tests retain responsibility for fit spies, filter
exhaustiveness and feature-block isolation; this test does not repeat them.
