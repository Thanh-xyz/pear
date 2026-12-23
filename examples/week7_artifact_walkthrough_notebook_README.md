# Week 7 artifact walkthrough (AP694)

Open `notebooks/week7_artifact_walkthrough_offline.ipynb` using the repository
`.venv` kernel, then Run All from the repository root or `notebooks/`.
The notebook calls `scripts.run_week7_analysis.run_week7_analysis` only with
`eval_split='val'`, seed 694 and a private timestamped directory allocated by
`src.reporting.new_report_run`. Each run writes a synthetic bundle (48 train,
16 validation rows, disjoint groups, three synthetic sources) and orchestrator
CSV/PNG/manifest artifacts under `data/processed/audits/`.

The display helper `notebooks/week7_artifact_walkthrough_view.py` creates fixtures
independently of tests, reconciles serialized outputs and checks hashes from bytes.
It does not implement routing or audit metrics. Inventory contains 13 CSVs,
6 PNGs, the error-summary JSON and an external hash of the manifest itself.
Displayed tables are reloaded CSVs. Rates and costs retain upstream definitions;
cost inputs are invented USD values, not measured billing.

This closes **offline wiring only** for week07:13–29 and demonstrates private
artifact/count reconciliation for :51. It does not accept real heldout runs,
manual review, real ablations, or numbers in shared `report/results/`.
All selected review cases remain `not_reviewed`. It does not load real labels,
call model APIs, download models, or import test fixtures.

Verification:

```sh
.venv/bin/python -m pytest tests/test_week7_artifact_walkthrough_notebook.py tests/test_run_week7_analysis.py -q
git diff --check
```

Tests execute a fresh kernel with network denied, check exact rendered HTML
against reloaded artifact DataFrames, count the six PNG displays, and prove that
both a wrong artifact hash and a wrong manifest row count are rejected.
