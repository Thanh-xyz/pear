# AP169 — synthetic source/tier reliability coverage

Open `notebooks/74_calibration_source_coverage_offline.ipynb` and Run All from a clean
Python kernel at the repository root or in `notebooks/`. No API or dataset is used.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/74_calibration_source_coverage_offline.ipynb
.venv/bin/python -m pytest tests/test_calibration_source_coverage_notebook.py
```

Seed 169 fixes 144 synthetic tier observations across two sources and three tiers.
Local/flash pool opposite calibration gaps: aggregate ECE is zero while each source
has ECE 0.25. Pro/source_B deliberately has no valid labels. Its null ECE/Brier
display as N/A; pro aggregate coverage is only 20/48. These are constructed examples,
not claims about real models or unbiased estimates of missing outcomes.

Every source×tier and aggregate row reports n_total/n_valid/n_skipped, coverage
(valid/total fraction), ECE and Brier (unitless on valid pairs). Aggregate metrics
are recomputed using `eval.plots.compute_reliability_bins`, not source ECE averages.
Three PNGs use the shared reliability plotter and annotate source coverage.

Each execution creates a timestamped directory under
`data/processed/autopilot/20261222-sol2/artifacts/AP169/`, using
`src.reporting.new_report_run` for its run ID. The directory contains fixture/hash,
metrics JSON (null preserved), tables, PNGs, report.md and an SHA-256 manifest.
Tests inject a fresh output root, deny networking, fitting and threshold selection,
and compare all metrics/bins to the shared reference function.

All samples remain `not_reviewed`. No calibrator fitting, threshold selection,
AP045/AP156 changes or live collection. Only the offline reliability tooling part
of week04:49 is covered; real calibration, real validation and R1–R7 remain pending.
