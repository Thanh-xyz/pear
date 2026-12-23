# AP387 — isotonic ranking ties notebook

Notebook: [`../notebooks/isotonic_ranking_ties_offline.ipynb`](../notebooks/isotonic_ranking_ties_offline.ipynb).
Harness (unchanged): [`isotonic_ranking_ties_offline.py`](isotonic_ranking_ties_offline.py), AP316 `run_control()`.

Closes only the **offline illustration** of week04:49. Does **not** tick calibration
on real validation data, its reliability diagram, or select an official calibrator.
This is not AP300 binning or AP361 in-sample/OOF analysis.
All fixtures remain synthetic and `review_status=not_reviewed`.

The notebook displays separate fit (8 rows) and evaluation (4 rows) partitions,
the harness fixture SHA-256 and source hash, evaluation score and summary tables,
all four positive–negative pairs, and a three-panel score plot with row IDs.
The four evaluation rows are never used to fit. Literal fixtures have `seed=null`.

Original AUC is 0.75. The strictly increasing affine control preserves 0.75
(it is **not Platt scaling**). Non-decreasing isotonic maps all four scores to 0.5:
six new ties among all six row pairs, including all four positive–negative pairs,
zero inversions, AUC 0.50. Three wins and one loss become ties; half-credit makes
the net AUC change −0.25. Non-decreasing is not equivalent to AUC preservation.
The notebook constructs a cross-join for presentation, not a second calibration
or aggregate AUC implementation. Summary metrics come directly from AP316.

From repo root, with existing dependencies only:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/isotonic_ranking_ties_offline.ipynb
.venv/bin/python -m pytest tests/test_isotonic_ranking_ties_notebook.py tests/test_isotonic_ranking_ties_offline.py -q
git diff --check
```

Run All starts a fresh kernel. Tests execute the cells again with socket/network
and available HTTP/OpenAI clients blocked, spy on the harness call, compare tables
and plotted coordinates to literal independent references, check sklearn AUC,
and validate saved PNG, continuous execution counts and provenance hashes.
No labels, external data, API calls, implicit artifact writes, production
thresholds or calibrator configuration are used/changed. Tests are scoped evidence,
not an independent acceptance decision or a quality claim for real data.
