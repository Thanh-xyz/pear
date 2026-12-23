# AP246 — offline chain stagnation notebook

Open [`76_chain_stagnation_offline.ipynb`](../notebooks/76_chain_stagnation_offline.ipynb)
and Run All in a clean Python kernel from the repo root or `notebooks/`.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/76_chain_stagnation_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_chain_stagnation_notebook.py
```

The notebook imports `eval.chain_stagnation.summarize_chain_stagnation` and the
existing synthetic fixture factory; no chain/evaluator rule is copied or changed.
Seven synthetic records cover A→A, A→B→A, changing text, whitespace differences,
empty/missing Solve text, failed Solve and malformed trace structure. Assertions
compare helper output to a frozen hand-count oracle: 2 findings on 2/7 records,
13/16 observed Solve slots, 4/7 sufficiently and completely observed records.
Seed and canonical JSON SHA-256 are printed. All samples are `not_reviewed`.

`FILTERS` accepts `split`, `config`, `mode`, `finding_kind` (None means all;
mode values are matched exactly as reported by the helper). Rerun only that cell to filter cached tables.
The two-panel figure deliberately describes the whole fixture, not the filter.
The coverage flags overlap; finding counts are occurrences, not record counts.

Exact UTF-8 equality is not mathematical equivalence. Verify is not ground truth;
findings are not correctness judgments. No findings does not imply no cycles.
Hashes are fingerprints, not anonymization. This is synthetic offline UI coverage,
not a difficult-set run, policy change, retry-budget change or quality estimate.
