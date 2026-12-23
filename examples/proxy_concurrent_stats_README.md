# AP194 — concurrent request accounting (offline)

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_proxy_concurrent_stats_reconciliation.py -q
```

The regression uses one real FastAPI app, ProxyPipeline and file-backed
RequestStore per schedule. TestClient is an in-process HTTP transport; no server
or model endpoint is opened. Network transports, Internet sockets/DNS and the
default inference factory are guarded. All database files are under pytest's
temporary directory.

Each of two schedules sends 12 distinct synthetic question IDs in observed
ascending order. A finite barrier proves all fake solver calls overlap; Events
release reverse and zigzag HTTP completion orders. Every synchronization wait
has a timeout, and cleanup releases outstanding waiters. There are no sleeps or
absolute latency thresholds. The thread-safe client ledger records exactly one
entry and one return per question. The router is stateless; cache is disabled.

Coverage per schedule: local/flash/pro each 4 requests, full 8 and hint 4.
Pro full uses the real C1 chain; hints cover local and flash, **not pro hint**.
Request-local routing observations and solver telemetry are distinct by ID.
One solver reports missing usage, another missing cost, a third missing input
tokens. Thus known routing components must not turn partial totals into full
totals: cost unknown for 2 requests, input unknown for 2, output/thinking unknown
for 1 each. Known request cost subtotal is $0.0715; full total and savings remain
unknown, not zero. These are synthetic accounting values, not provider prices.

Assertions reconcile HTTP identity/content/trace/usage, a separate SQLite
`mode=ro` connection, the client ledger and `/stats`. They check unique HTTP IDs
and question hashes, exact row/completion order, tier/mode distributions,
request-local tokens/cost/latencies, cost coverage, cache counters and p50/p95
recomputed from observed database latencies using independent interpolation.
`/stats` currently exposes tier counts and cost coverage, **not mode counts or
token aggregates**; those are reconciled per request through HTTP/SQLite.
Repeated stats reads must not log additional requests.

This evidence covers concurrent offline accounting for POST and `/stats` only.
It does not replace live benchmarks, load/capacity testing, retry/failure races,
multi-process SQLite writers, cache ordering, LLM-router state tests, or lifecycle
tests. No production or pre-existing test file is modified.
