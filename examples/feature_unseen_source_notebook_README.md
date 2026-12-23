# AP266 — AP238 notebook interface

Open [`92_feature_unseen_source_offline.ipynb`](../notebooks/92_feature_unseen_source_offline.ipynb).
Run All calls `examples.feature_unseen_source_offline.run_example(seed=SEED)` once.
The original harness and `eval.feature_ablation` remain unchanged. No downloads,
live API, held-out labels, split changes or threshold selection occur.

## Views

- Seed 238, fixture SHA-256, train-only vocabulary, input nonmutation and null usage/cost.
- All four conditions × three variants; evaluator audit with fit/eval IDs and one fit per head.
- Known/unseen counts per six eval rows; comparison flags and prediction-change counts.
- Actual source feature blocks and predictions paired by string ID across conditions.
- `filter_cached(frame, condition=None, variant=None, id=None)` returns a detached
  pandas view copy; changing selectors never refits. All selected rows default to
  `not_reviewed`, not a human review assertion.
- One two-panel figure: synthetic accuracy (fraction, denominator 6) and changed
  predictions (IDs, denominator 6), with zero-origin axes and variant legends.

Unknown sources all share the zero source block. Renaming/permuting them therefore
leaves features/predictions unchanged. The known control changes only one source
column for eval-0 in the source variant; prediction change is **not required**.
The source variant remains `diagnostic_only`.

## Verification

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/92_feature_unseen_source_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_feature_unseen_source_notebook.py tests/test_feature_unseen_source_offline.py -q
git diff --check
```

Tests compare the UI with the real AP238 oracle, block networking during in-process
replay, verify fit/eval disjointness, source-block invariance, cached filtering and
nonmutation. Saved-output tests require actual clean execution before acceptance.

This closes only the offline stress-test presentation for week07 lines 25–28.
`synthetic_target_accuracy` is **not APGR or real LOSO**. Unknown-source invariance
does not establish absence of source shortcuts or real-data generalization.
No duplication of AP111/AP137 LOSO, AP232 group purge or AP259 fit-seed stability.
