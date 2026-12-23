# AP568 — synthetic local-first calibration observation view

Open [the notebook](../notebooks/calibration_cascade_observation_bias_offline.ipynb).
It imports `make_fixture`, `observation_view`, and `run_control` from
[AP526](calibration_cascade_observation_bias_offline.py), which delegates metrics to
`eval.plots.compute_reliability_bins`. No evaluator, fit, mask policy or threshold
is reimplemented. The notebook is read-only and makes no artifact writes on Run All.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/calibration_cascade_observation_bias_offline.ipynb
.venv/bin/python -m pytest tests/test_calibration_cascade_observation_bias_offline.py tests/test_calibration_cascade_observation_bias_notebook.py
```

The per-tier summary shows total/observed/unobserved question–tier slots,
observation fractions, and Brier/ECE for oracle_all versus observed_only.
Counts observed are 8/4/2 out of 8; conditional Brier is .25/.3125/.390625
versus oracle .25/.1875/.109375. The eight synthetic IDs expose the observation
mask and NaN scores/outcomes. They are all `not_reviewed`, not real reviewed data.
Three reliability panels use the harness's same four fixed bins and scope-specific
denominators. Empty bins are omitted, not plotted at zero; each tier has only one
occupied bin. Fully observed metrics and bins are asserted identical across scopes.

Preserving missingness prevents invented errors but does not remove selection.
Brier changes alone need not imply miscalibration; ECE/reliability supply the witness.
Complete oracle outcomes exist **only in the synthetic fixture**. This does not
identify skipped real outcomes, justify reweighting at zero observation propensity,
or measure whole-val calibration. The correctness-driven mask models checked
collection, not inference-time access to correctness.

This closes the offline interpretation sub-item of **week04:49** only. Real-val
calibration and the week04:50 R1–R7 table remain incomplete. No model/network call,
label collection, real mask modification or calibration fit is performed. Metadata
retains synthetic/not_reviewed, deterministic literal fixture (`seed=null`), fixture
and harness SHA-256; unknown usage/cost remain null. Tests block socket networking,
execute cells from an unrelated working directory, compare harness outputs and
plot coordinates, and inspect clean saved outputs/provenance.
