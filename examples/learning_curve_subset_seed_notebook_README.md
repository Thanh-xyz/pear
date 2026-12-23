# AP271: subset-seed notebook (offline only)

Open [`97_learning_curve_subset_seed_offline.ipynb`](../notebooks/97_learning_curve_subset_seed_offline.ipynb)
and Restart & Run All using the repo `.venv` kernel, from the repository or
`notebooks/` directory. It calls AP227 `run_example()` exactly once, with no
`output_dir`, and writes no report/results files. Its saved outputs contain the
tables, provenance hashes and one PNG (six metric panels).

The five predeclared **sampling** seeds (11/23/37/53/71) vary train groups,
not classifier fit randomness (fixed at 42). Fractions are 10/25/50/100%;
20 runs share 48 synthetic evaluation rows. Per-run counts and per-metric
`n_defined / n_seeds` accompany all curves. The median and min–max envelope
include every seed; this is a descriptive range, **not a population CI**.
There is no best-seed choice, feature ablation, live API or real-data claim.

`manifest_view(sampling_seed=None, fraction=None)` filters the cached train
membership table (string IDs, group IDs, membership, fit/evaluation hashes,
`not_reviewed`). Unmatched selections return an empty table with unchanged
columns, without refitting. The displayed example is the first predeclared
seed/fraction, not a metric-selected sample. Full synthetic questions and
training arrays are not dumped into notebook output.

Verification:

```sh
.venv/bin/python -m pytest tests/test_learning_curve_subset_seed_notebook.py tests/test_learning_curve_seed_sensitivity_offline.py
git diff --check
```

Tests execute all code cells in an isolated namespace, block network and real
data readers, verify single in-memory delegation and AP227 parity, assert no
report/results writes, check empty filters and undefined metrics, and validate
saved clean-kernel execution counts, numerical outputs and PNG signature.
The saved notebook was also executed via nbclient from a fresh kernel; visual
inspection and hashes are documented in the AP271 artifact directory.
This closes only offline presentation/verification, not the real-data
week07 learning curve or any recommendation about the number of labels needed.
