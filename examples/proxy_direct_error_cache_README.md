# AP352 — direct local/flash error/cache regression (offline)

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_proxy_pipeline.py tests/test_proxy_direct_error_cache.py
git diff --check
```

The new regression covers **24 combinations**: local/flash × full/hint ×
error with/without text × known usage/missing usage/prior-attempt usage unknown.
Both the router and generated responses are mocks; the cache uses an injected
constant encoder. No default client, model download, credentials or HTTP is needed.

For each combination the same question is submitted four times:

1. Error response: miss; error survives in response, step trace and SQLite.
2. Another error: still a miss; router and client call counts increase.
3. Successful response: still a miss; the client really runs before cache insertion.
4. Exact cache hit: returns the successful text without another router/client call.

Known failed-call token/cost observations remain in accounting (including the
aggregate known spend). Missing usage remains `None`/SQL `NULL`; unknown earlier
attempt cost makes total spend unknown without discarding known token counts.
Provider latency is retained in the trace; request wall-clock latency is persisted
separately, not equated to the synthetic provider duration.

The current production contract already propagates direct-step errors to the
cache insertion gate, so this task changes no production code. The existing
partial/unknown-usage local regression remains intact. The cascade callback is
also checked: errors do not reach it or trigger escalation.

Scope is only synthetic direct-response error handling and cache eligibility.
This does not validate chain-step failures (AP057), rejected C2 verification
(AP142), transport exceptions, real provider retries, semantic-cache quality,
live pricing/performance, demo acceptance or the whole week-6 pipeline.
