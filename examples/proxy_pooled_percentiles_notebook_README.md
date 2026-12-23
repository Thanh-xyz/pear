# AP415 — pooled proxy percentile notebook

Open [the notebook](../notebooks/proxy_pooled_percentiles_offline.ipynb) and Run All
with the repository `.venv` kernel (working directory: repository or `notebooks/`).
It imports the unchanged [AP330 harness](proxy_pooled_percentiles_offline.py).
Each run owns fresh SQLite files inside a `TemporaryDirectory`; they are deleted
before rendering. No collection database, API, model, or credentials are used.

Two tables show coverage (9 batch/pooled rows) and p50/p95 comparisons (6 rows).
One figure has two panels, zero-based ms axes, legends, synthetic-data labeling,
and observed/total request denominators. All-missing is null, not a zero bar.
The JSON output preserves nulls, deterministic fixture/source SHA-256 hashes,
`seed: null` (no randomness), and `review_status: not_reviewed`.

Complete: 13/13 observed requests; missing: 13/16; all_missing: 0/7.
Pooled p50/p95 = 30/1400 ms in both observed cases. The complete-case batch-p95
mean = 1014.5 ms; request-weighted mean = 1075.076923 ms, **neither 1400 ms**.
The independent sorted-request linear-interpolation oracle agrees with pooled
values within absolute 1e-9 ms (relative tolerance 0). Request weighting includes
missing rows by design to match AP330; do not use either averaging method for
percentiles. Even weighting by observed counts is not generally valid.

Verification:

```sh
.venv/bin/python -m pytest tests/test_proxy_pooled_percentiles_notebook.py tests/test_proxy_pooled_percentiles_offline.py
git diff --check
```

The notebook test starts a clean kernel, blocks socket network access, guards
every SQLite connection to the temporary fixture directory, verifies saved
outputs against replay (only random HTML table IDs/object addresses normalized),
checks chart axes/legends and compares results with the existing harness.
No temporary paths appear in saved evidence. This closes only offline pooling
verification: **not** actual wall-clock latency benchmarking, network latency,
production percentile accuracy, or an AP382 `/stats` contract change.
