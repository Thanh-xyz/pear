# Offline cache concurrency replay (AP317)

Run from the repository root, without API keys, server, model download or ledger:

```bash
.venv/bin/python -m examples.cache_stampede_offline
.venv/bin/python -m pytest tests/test_cache_stampede_offline.py
```

`measurement_kind=synthetic_concurrency`. This calls the real `ProxyPipeline`,
`SemanticCache` and SQLite `RequestStore` with a fake flash router/client and a
constant fake encoder. Network/default inference paths are blocked. Each schedule
gets its own empty cache and temporary database; all temporary files are removed.

For two identical initial requests plus one post-fill follow-up:

| Schedule | Response cached flags | Generator callbacks | Synthetic per-request USD | Stats requests / hits |
|---|---|---:|---|---|
| Sequential | false, true, true | 1 | 0.01, 0, 0 | 3 / 2 |
| Concurrent cold misses | false, false, true | 2 | 0.01, 0.02, 0 | 3 / 1 |

Totals are respectively **0.01** and **0.03 synthetic USD**. Prices are deliberately
request-index-dependent fixtures, not provider prices or realistic billing.
Hit rates are 2/3 and 1/3 including the follow-up. Callback logs, response costs,
persisted rows and `get_stats()` totals are independently reconciled. Both final
caches contain one entry: entry count is **not** a generation counter.

The concurrent fake callbacks wait at a barrier and then an event, with timeouts.
Before release, both lookups have missed, both generators have entered, no answer
has returned, and cache/store are still empty. Cleanup always releases/aborts the
waiters and joins the executor. Tests inject a failed participant and repeat the
harness to check cleanup and isolation. There are no sleeps or timing races used
to establish overlap.

## Current limit, not a production change

`SemanticCache` is thread-safe but provides **no single-flight inference**.
Concurrent misses may independently generate answers before either publishes an
entry. This example demonstrates that permitted duplicate work; it does not add
coalescing, change cache semantics or modify the production pipeline. A later
identical request hits without any further generator call.

This closes only the offline cache-concurrency verification portion associated
with week06 lines 22 (pipeline/cache/router), 34 (request/cost/hit stats) and 60
(reproducible README). It uses the stats store directly, not an HTTP `/stats`
server test. It is **not acceptance of a real benchmark**: real provider pricing,
production latency, production contention and real savings remain unknown/null.
Barrier waiting and synthetic fixture durations must never be advertised as
production latency. No runtime pins or shared tracking files are changed.
