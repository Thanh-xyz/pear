# AP674 — correlated permutation, offline rendered evidence

Reproduce from the repository root:

```bash
.venv/bin/python -m pytest tests/test_feature_correlated_permutation_notebook.py tests/test_feature_correlated_permutation_rendered_tables.py -q
```

The rendered tests start a fresh Python kernel, clear stored outputs, execute every
notebook cell with network access blocked, and override `ARTIFACT_ROOT` to pytest's
isolated directory. For retained evidence append
`--basetemp=data/processed/autopilot/20261222-sol2/artifacts/AP674/reproduction-UNIQUE`.
Use a **new** directory: pytest removes an existing basetemp directory.
The notebook's standalone default also points to AP674, never AP443.

The tests parse actual HTML summary/split/witness tables, reconcile exported CSVs,
and inspect the plotted point coordinates and errorbar segments (not image existence).
Negative controls alter mean and SD HTML cells while keeping CSVs unchanged.
Fit is recorded inside the fresh kernel: exactly one train-only fit, unchanged
fixture and frozen classifier through all cells. Seeds, classifier, split and
thresholds are unchanged from AP443.

Figure caption: **SYNTHETIC**, 800 evaluation rows / 400 groups; decrease in
accuracy in percentage points from the same frozen classifier. Points are means;
errorbars are **sample SD (ddof=1) across 40 permutation seeds**, conditional on
this fixture and fit. They are not confidence intervals or causal effects.
The separate deterministic witness uses 16 rows, not the evaluation denominator.

All synthetic samples remain `not_reviewed`. Suitable only as a method illustration
for offline reports/slides; not real embedding/manual/source feature ablation,
not retraining ablation, not production or held-out evidence. Actual week07 feature
ablation remains **pending**; real cost/latency are **unknown**. No new experiment,
model API, labeling or data download is performed.
