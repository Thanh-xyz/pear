# Cache overhead notebook (AP389)

Open [`cache_overhead_break_even_offline.ipynb`](../notebooks/cache_overhead_break_even_offline.ipynb).
It calls AP314's [`run_example`](cache_overhead_break_even_offline.py) unchanged;
no production cache/pipeline or gold rules are modified.

From repository root:

```sh
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/cache_overhead_break_even_offline.ipynb
.venv/bin/python -m pytest tests/test_cache_overhead_break_even_notebook.py tests/test_cache_overhead_break_even_offline.py -q
```

Dependencies: repository venv with pandas, matplotlib, nbformat, nbconvert and
the Python kernel. No dataset, credentials, network or API calls are needed.
Harness replay blocks socket/DNS/default model clients; tests additionally deny
network throughout cell execution. Notebook does not implicitly write artifacts.

The notebook presents assumed durations in **ms/event**, paired request ledgers
(25 pairs), event counts, component totals, and one figure with two panels.
Low (5 requests): off/on 525/851 ms, savings −326 ms despite 2 generations avoided.
High (20 requests): 2100/1001 ms, savings 1099 ms with 17 generations avoided.
Both sides return the same answers and match synthetic gold. Review status is
`not_reviewed`; this is not an independent gold review.

This is a **serial model with assumed exclusive durations**, not a wall-clock
benchmark. Encoder work nested inside lookup/put is counted separately, once.
The break-even value uses the harness formula conditional on request count,
cold start and observed semantic/exact hit composition. It is not universal.
Hit-rate denominators are requests; semantic-fraction denominators are hits.
Fixed fixture seed is null (no randomness). Fixture, harness and deterministic
result SHA-256 are printed for provenance.

`real_cost_usd`, `real_token_usage`, `measured_end_to_end_ms`, provider prices and
real savings remain null. No network variability, queueing, concurrency, capacity
or rebuild overhead is estimated. This supports only offline illustration for
weeks 5–6: **it does not prove SLA hit <50 ms**, real router/network wall-clock
latency or real savings. Do not tick live-latency acceptance from these outputs.
