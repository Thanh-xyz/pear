# AP277 — offline paired LOSO group-purge view

Open [the notebook](../notebooks/loso_group_leakage_control_offline.ipynb) and Run All
with the repository environment. It calls AP232 `run_example()` with no arguments:
no artifact directory, API, real data or repository split changes. The classifier,
purge policy and paired predictions remain in the existing helper.

The notebook shows all eight policy/fold summaries and actual fit/evaluation IDs,
purged groups, and cross-source shared-group witnesses for the deliberately leaky
control. `select_fold('synthetic-D')` returns cached, detached pandas views; change
`FOLD` and rerun only the view cell to inspect another source without fitting.
Questions and gold labels are not dumped. Selected rows are `not_reviewed`.

Both policies retain `invalid_for_reporting=true`. Each paired bar is explicitly
**control-minus-standard**, in accuracy proportion units, with nine identical
evaluation rows per policy and matching evaluation hashes within each fold.
This is a synthetic mechanism demonstration, not an estimate of real leakage,
not official train-three/test-one LOSO, and not evidence of reviewed gold.

Verification:

```bash
.venv/bin/python -m pytest tests/test_loso_group_leakage_control_notebook.py tests/test_loso_group_leakage_control_offline.py -q
git diff --check
```

Only the offline leakage-control subsection of week07:28 is eligible for closure;
official LOSO and source-memorisation evaluation remain pending coordinator review.
