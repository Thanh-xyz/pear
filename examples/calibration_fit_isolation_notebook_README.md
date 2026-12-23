# AP416 — calibration fit/predict isolation

Open `notebooks/calibration_fit_isolation_offline.ipynb` and Run All from the
repository root (or `notebooks/`) with the repo `.venv` kernel. No network, model
API, real validation/test labels or threshold selection is required.

The notebook imports AP183's fixture, frozen-score router, fitted-state snapshot
and controls via `run_notebook_control`. The extension retains the original
`run_control` contract and adds deletion of evaluation-label keys, a learned-state
snapshot for inverted calibration labels, and synthetic Brier summaries.

For Platt and isotonic separately, compare baseline against inverted, permuted
and deleted evaluation labels. Both reused and freshly fitted calibration paths
are checked with `rtol=0, atol=1e-12`; learned state equality is exact. The
inverted-calibration-label control must change predictions by more than 0.05.
Missing evaluation labels have Brier `null`, denominator zero, not 19 errors.
The chart intentionally excludes that undefined score and states the denominator.

All 67 fixture records are synthetic and `not_reviewed`: 48 calibration and 19
evaluation. Saved JSON includes seed 183, source SHA-256 and fixture SHA-256.
Tables separate learned-state invariance from evaluation metrics. This establishes
only the tested fixture's data-flow isolation, not general absence of leakage,
calibration quality on real data, reliability-diagram completion, or optimism / OOF
results. No official policy or threshold is changed.

Verification:
```
.venv/bin/python -m pytest tests/test_calibration_fit_isolation_notebook.py tests/test_calibration_fit_isolation_offline.py
git diff --check
```
