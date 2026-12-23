# AP565 — notebook source coverage (offline)

Open [the notebook](../notebooks/learning_curve_source_coverage_offline.ipynb).
It calls AP542's `build_fixture` / `run_example` without changing sampling,
evaluation, labels, thresholds, or real splits. See the
[AP542 contract](learning_curve_source_coverage_README.md).

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/learning_curve_source_coverage_offline.ipynb
.venv/bin/python -m pytest tests/test_learning_curve_source_coverage_notebook.py tests/test_learning_curve_source_coverage_offline.py -q
git diff --check
```

Run All works from the repository or notebook directory, offline. Outputs include
8 requested/actual budget records with group-ID membership, a fixed evaluation
panel SHA-256 for every fit, 24 source coverage records, and a four-axis chart
showing train rows and groups with explicit zero bars/labels for absent sources.
Budget denominators are available groups per branch; synthetic source accuracy
uses that source's 15 evaluation rows (45 overall), not train counts.

Source discovery exposes 1/1/2/3 sources at 10/25/50/100% groups; same-source
growth keeps source A. Evaluation IDs/content stay fixed in both branches.
The smaller same-source branch is not matched-budget; source tags are engineered
provenance, not real domain shift. This completes only an offline week07:24
notebook diagnostic and informs :28, not real AUC/APGR acceptance or LOSO.
All synthetic metadata stays `not_reviewed`; no real data/API is accessed.

Tests execute a fresh kernel with outbound connections blocked, compare saved
and fresh evidence, and reconcile coverage/membership with AP542. They do not
implement a second sampler or train a replacement router.
