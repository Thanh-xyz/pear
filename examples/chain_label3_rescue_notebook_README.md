# AP139 — paired label-3 rescue notebook

Open `notebooks/66_chain_label3_rescue_offline.ipynb` and Run All from a clean
Python kernel. All 80 rows are synthetic and `not_reviewed`; two splits
(`synthetic-val`, `synthetic-test`) and two modes (`hint`, `full`) are present.
No real test, chain execution, API, CI or Verify/retry analysis is performed.

`notebooks/chain_label3_rescue_offline.py` is only a fixture/presentation adapter.
It imports `compare_chain_logs` and `summarize_chain_strata` unchanged. Input is
validated globally, then ONE exact split/mode is selected before comparison.
Edit `SPLIT, MODE` explicitly to view another scope. No pooled delta is shown.

Default C0 → C2-mix scope: 9 matched IDs (7 graded, 1 error, 1 unknown),
one unmatched per side. Both explicit labels=3: N=6 matched, n=4 graded,
one of each correctness transition. Incremental right rescues=1, lost left
rescues=1; helper rescue rates are 2/4 on each side, delta=0.
The all-group denominator N includes error/unknown but not unmatched or missing
labels: 1/6 is descriptive coverage, not an imputed correctness estimate.
One label-2 and two missing/partial-label matched pairs are excluded from label 3.
The helper's `n_label_metadata_unknown` counts ALL matched pairs with either
label absent, not a subset of the explicit-label-3 group.

The notebook displays separate strata, coverage/error/unknown, unmatched IDs,
label-3 pairs, rescued/lost IDs and excluded-label IDs. One transition count
chart has scope, axes, units, legend, zero baseline and both denominators.
Undefined metrics remain null/NA; unknown/error are never counted wrong.
Per-config strata label3_total is not the paired label-3 denominator.

Artifacts: `data/processed/autopilot/20261222-sol2/artifacts/AP139/` contains
fixture, helper outputs, provenance with seed/hash, CSV tables, embedded PNG,
timestamped report created with `new_report_run`, and verification evidence.
The seed documents deterministic fixture identity; no random model simulation
or statistical inference is involved.

Checks:
```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/66_chain_label3_rescue_offline.ipynb --output 66_chain_label3_rescue_offline.ipynb --output-dir notebooks --ExecutePreprocessor.timeout=180
.venv/bin/python -m pytest tests/test_chain_label3_rescue_notebook.py tests/test_chain_comparison.py tests/test_chain_strata.py
git diff --check
```

Tests assert hand counts, missing-label exclusion, unknown/error treatment,
permutation invariance, added-other-mode isolation, empty scope, saved output,
CSV/helper parity and embedded-image byte parity. Real val running/grading and
any claim about real improvement remain open; coordinator owns shared tracking.
