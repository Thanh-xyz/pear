# AP701 — preflight leakage ledger (offline)

Run from repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/ablation_preflight_leakage_offline.ipynb --inplace --ExecutePreprocessor.timeout=180
.venv/bin/python -m pytest tests/test_ablation_preflight_leakage_notebook.py tests/test_ablation_identity_guard.py tests/test_ablation_content_overlap.py -q
```

The notebook imports `notebooks/ablation_preflight_leakage_view.py`, which calls the
three real APIs in `eval/ablation.py`. No guard is reimplemented. Factories, fits
and evaluators are spies; no predictions, accuracy or AUC are reported.

The 38-case matrix covers duplicate IDs, shared groups, exact/NFD/whitespace
content collisions, and distinct numbers, inequalities, case, exponents and
accents. An actual clean API call supplies the one-row tiny-subset witness;
collisions are then placed outside that subset with seed 42 unchanged.
LOSO checks later folds before any callbacks. Unlike paired APIs, LOSO **purges**
shared groups; the valid purge control is accepted, while exhausted training
folds are rejected. This distinction preserves the production contract.

The raw event ledger is retained as machine-readable notebook JSON and checked
against independently specified counts. Callback copies are deliberately
mutated, and caller frames must remain identical. Full input fingerprints are
retained without printing datasets. Selected synthetic cases are `not_reviewed`.
This is only an offline preflight supplement to week 7, not real ablation
training/evaluation and not AP694 metric/feature analysis. There are no figures;
tables report callback counts per invocation, not model performance.
