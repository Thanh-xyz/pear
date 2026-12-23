# AP165 — synthetic source shortcut negative control

Run offline from the repository root:

```bash
.venv/bin/python examples/source_shortcut_control_offline.py --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP165
.venv/bin/python -m pytest tests/test_source_shortcut_control_offline.py
```

The shared `eval.feature_ablation.run_embedding_feature_ablation` fits three real
logistic regressions exactly once each: embedding only, embedding + manual, and
embedding + manual + source. No core ablation changes, downloads, encoder or API.
24 training rows and 8 evaluation rows have disjoint IDs, groups and questions.
Vectors are constant toy vectors. Synthetic targets deliberately correlate only
with source, to make sensitivity observable rather than imply useful prediction.

After fitting, a seeded bijection permutes **only evaluation source**. The same
heads predict on copied evaluation matrices: only the source one-hot block is
replaced, using the frozen train vocabulary. Questions, vectors, targets, IDs,
groups, order and evaluation membership are unchanged. The manual scaler and
heads are not fit again; a before/after serialized-state equality check guards
this. Unseen valid sources produce all-zero source blocks; missing, null, blank
or non-string sources raise `ValueError`, matching the shared module contract.

`paired.csv`/`paired.json` contain one row per (variant, ID), both predictions,
source values, correctness and paired correctness delta. `report.json` records
accuracy before/after and after-minus-before delta, changed count, actual fit
count, fit IDs, seed, source donor IDs, membership, hashes and null usage/cost.
`fixture.json` includes the exact vectors; `permuted_eval.json` records the sole
intervention; `manifest.json` hashes exported bytes. Fitted-state pickle hash is
an in-process audit, not a cross-version portability guarantee.

Expected default result: non-source heads change 0/8 predictions (accuracy 0.5
before/after); source head changes 8/8 (accuracy 1.0 -> 0.0, delta -1.0).
This is a deliberately constructed **synthetic sensitivity diagnostic**, not
evidence that a real router memorizes sources, real ablation acceptance, LOSO
acceptance, policy/threshold selection, or any change to actual routing labels.
