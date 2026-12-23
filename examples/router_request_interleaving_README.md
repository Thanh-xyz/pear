# Request-local router accounting — AP143

Offline regression: [test suite](../tests/test_router_request_interleaving.py).
No production code changes, model calls, encoders, or SQLite stores are needed.

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_router_request_interleaving.py tests/test_proxy_router_accounting.py tests/test_llm_router.py tests/test_llm_router_aggregate_numeric.py
```

The test-only router pauses after `super()._rate_with_telemetry()` records the
held request's observation, before returning it to routing. An Event signals
this exact boundary. The second request completes its entire proxy answer
before the first is released. Consequently shared history has a newer tail
when the first request resumes. Both A-held and B-held schedules are tested;
there are no scheduling sleeps. Every wait/future has a five-second timeout,
and `finally` releases the held request even when an assertion fails.

The accounting oracle uses distinct scripted router replies and the fake
solver's per-question call records, never shared router history. Assertions
cover input, output, thinking tokens, cost, trace attribution, and each actual
solve call (local → flash cascade; Pro C1 fallback on router exception).
Known, missing-usage, and raised-router scenarios run with both held identities.
Unknown router usage stays `None` in the affected response and does not infect
the successful response; fallback routing is not a model-correctness label.

Two additional schedules exercise forced routing and an explicitly preloaded
cache hit while A is paused. Neither may add a router call; forced solves are
still accounted, while a cache hit has known zero incremental tokens/cost.
Each test owns its in-memory cache and uses no request store. Socket connection
and DNS entry points are blocked by an autouse fixture; all clients are fakes.

Scope: eight deterministic pipeline regressions, not an HTTP transport load
test, scheduler stress test, latency benchmark, or real validation benchmark.
Week04's real val benchmark remains open. Synthetic USD values are accounting
fixtures, not verified provider prices.
