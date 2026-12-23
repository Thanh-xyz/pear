# AP309 — synthetic timeout survivorship notebook

Open `../notebooks/benchmark_timeout_bias_offline.ipynb` with the repository
`.venv` kernel and Run All from a clean kernel (working directory: repo or
`notebooks/`). No API, real logs, secrets or benchmark test-once are used.
The saved outputs include a fixture SHA-256, harness SHA-256, coverage tables
and a two-panel p50/p95 plot in ms. Deterministic fixture; no random seed needed.

The notebook imports `synthetic_fixture` and `summarize_fixture` from
`examples/benchmark_timeout_bias_offline.py`; it does not copy metric rules.
CLI reference: `.venv/bin/python examples/benchmark_timeout_bias_offline.py`.
Regression: `.venv/bin/python -m pytest tests/test_benchmark_timeout_bias_notebook.py`.
Rendered-output regression (AP685):
`.venv/bin/python -m pytest tests/test_benchmark_timeout_rendered_tables.py tests/test_benchmark_timeout_bias_notebook.py tests/test_benchmark_timeout_bias_offline.py -q`.
This parses actual coverage, latency, filtered and no-success HTML from a fresh
network-denied kernel. Eight targeted HTML mutations test quantiles, coverage
denominators and unknown-to-zero substitutions. All columns are rendered rather
than allowing pandas to hide metrics behind an ellipsis.
The regression executes NotebookClient from a fresh kernel with outbound
socket/DNS/urllib calls denied inside that kernel, then checks exact tables,
empty filters, no-success/all-missing views and figure semantics separately.

Edit `CONFIG_FILTER` and `STATUS_FILTER` (lists or `None`) in the filter cell.
The full envelope is validated for paired IDs first. Filtered per-config views
may have different populations and are descriptive, not paired comparisons.
Unknowns display as pandas NaN/None, never fabricated zero metrics. Review status
defaults to `not_reviewed`.

For the same eight IDs, timeout_heavy looks faster among successful requests
(p50 15 vs 150 ms; p95 19.5 vs 195 ms) but has lower completion (3/8 vs 7/8)
and larger all-attempt observed elapsed (p50 1000 vs 140 ms; p95 1000 vs 194 ms).
Elapsed coverage is 7/8 in each config; success-elapsed coverage is 2/3 vs 6/7.
Cost coverage is independently 4/8 vs 8/8. The $0.032 known subtotal for
timeout_heavy is not a total; its total remains unknown.

Timeout elapsed is right-censored waiting time, **not completion latency**.
All-attempt observed elapsed excludes missing values and mixes success, timeout
and transport error; it is not an uncensored latency/SLA estimate. Failures have
unknown correctness and no routing label. This closes only the offline
post-processing illustration associated with week 6 lines 52–54, not actual
wall-clock collection, confidence intervals, or simulation/live reconciliation.
