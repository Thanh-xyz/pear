# AP238 — unknown-source vocabulary control (offline)

Run from the repository root:

```bash
.venv/bin/python examples/feature_unseen_source_offline.py --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP238
.venv/bin/python -m pytest tests/test_feature_unseen_source_offline.py
```

The example fits **real logistic regression** via `run_embedding_feature_ablation`
for all three variants and four conditions, holding train rows, embeddings, toy
targets and seed 238 fixed. The synthetic fixture contains 12 train and 6 eval
rows, with disjoint IDs, groups and literal question content. Vectors are identity
markers, not language-model embeddings. No API, download or dataset modification.

Conditions: unseen baseline, bijective unseen rename, unseen-name permutation,
and a known control replacing only the first eval source with `known-1`.
Train vocabulary remains `known-0`, `known-1`. Unknown rows have an all-zero
source block; known control activates exactly the second source column.
Each condition is fitted afresh to test the shared implementation, rather than
reimplementing its source encoder. Fitted-head hashes, feature matrices and
predictions are compared to baseline. No accuracy direction is required for the
known control.

Artifacts: `fixture.json`, `conditions.json`, `paired.json`, `report.json` and
SHA-256 `manifest.json`. The report names the metric `synthetic_target_accuracy`,
includes known/unseen row counts per condition/variant, vocabulary,
`diagnostic_only`, fit/eval ID audits and fixture hash. Usage/cost are unknown
(`null`), not free-API claims. Tests block socket networking, check input
nonmutation and evaluator order, and fit successfully with eval labels absent.

**Interpretation limit:** renaming unknown source strings cannot change a block
already mapped to zeros. This tests encoding invariance, not useful prediction,
absence of source shortcuts, APGR, true LOSO, or real-data generalization. It
partially supports week07 regression coverage only; it does not close those
scientific acceptance criteria. Production implementation and old tests remain
unchanged.
