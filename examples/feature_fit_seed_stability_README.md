# AP216 — paired training-seed stability (offline)

Run from repo root:

```sh
.venv/bin/python examples/feature_fit_seed_stability_offline.py --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP216
.venv/bin/python -m pytest tests/test_feature_fit_seed_stability_offline.py -q
```

Uses the owned AP107 synthetic fixture: 24 train rows / 12 groups, 12 eval
rows / 4 groups, fixed four-dimensional toy vectors (not encoder outputs).
Toy labels are not routing labels. Membership is disjoint by ID, group and
normalized literal content; this is not semantic paraphrase detection.
There is no sampling, split change, label perturbation, feature regeneration,
feature selection or seed search. Every invocation locks seeds 11/23/37/53/71
and three configurations: embedding, +manual, +manual+source (diagnostic only).
The API accepts reordered seed/config iteration for reproducibility testing;
custom seed lists are exploratory overrides, not the default registered run.

Each cell actually fits a RandomForestClassifier: 13 trees, depth 3,
max_features=sqrt, bootstrap=True, n_jobs=1, random_state=paired seed.
The class and hyperparameters are identical across configurations; only the
feature columns change. As expected, sqrt feature subsampling operates on each
configuration's own dimension. Manual scaling and source vocabulary are fit on
train only, once, before the seed loop. The feature matrices are frozen and reused.
Prediction occurs before metric evaluation; eval labels do not enter fit/predict.

`stability.json` contains the full fixture/hash, shared membership/hash,
preprocessing, exact recorded fit matrices/targets/feature names, fit-input hashes,
head parameters, eval feature hashes, predictions, per-cell accuracy, accuracy
mean/min/max, paired accuracy deltas versus embedding-only and delta mean/min/max.
Sign-change count traverses increasing numeric seeds, dropping zeros; positive,
zero and negative counts are also reported. Numeric seed order is bookkeeping,
not a temporal trajectory. No rank reversal is required. `manifest.json` hashes
the serialized JSON file. Strict JSON rejects NaN/Infinity. Socket connection and
DNS entrypoints are blocked within each run (an accidental-network guard, not an
OS sandbox); tests also apply the guard. No downloads or model API calls.
Usage/cost are unknown/null, not measured zero.

This measures **training-seed variation conditional on one fixed dataset**.
AP107/AP145 group bootstrap resamples evaluation groups to describe uncertainty
conditional on predictions; AP210 contrasts group-size weighting estimands.
Neither those procedures nor these five paired seeds are five independent
datasets. No population confidence interval, significance claim, real-feature
winner or deployment choice is supported. Real held-out ablation and week07:25
overall acceptance remain pending; this harness addresses only offline method
stability. AP205 label-noise intervention is separate and is not performed here.
