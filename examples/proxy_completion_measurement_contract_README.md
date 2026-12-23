# Completion measurement contract — offline

This checks the `x_router` tier/cost/latency part of
[week06, line 32](../docs/templates/weeks/week06.md), at the
`POST /v1/chat/completions` HTTP boundary. It does not certify the entire week06
checklist, live API interoperability, provider pricing, or benchmark performance.

For the three **top-level** fields `cost_usd`, `latency_ms`, and `router_ms`:

- Preserve ordinary Python `int`/`float` values that are finite, nonnegative,
  and at most `sys.float_info.max`, including measured zero. Do not convert types.
- Emit JSON `null` for missing/unknown values, NaN, either infinity, negatives,
  booleans, strings, containers, or integers beyond that float range.
- Validate fields independently. Never replace unknown cost/latency with zero.
- Do not mutate the injected pipeline result or dispatch additional requests.

The contract applies in both `full` and `hint` modes. Token usage, message
validation, routing labels, and the hint-trace allowlist are unchanged. Trace
measurements have their own contract (invalid trace fields are omitted, not
changed into top-level null fields).

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_proxy_app.py tests/test_proxy_completion_measurement_contract.py tests/test_proxy_http_usage_contract.py tests/test_proxy_hint_measurement_overflow.py
git diff --check
```

The new tests use `TestClient`/ASGI in-process with a fake pipeline and network
guards: no server, provider call, credentials, labeling, or test-once run.
They parse strict JSON, preserve valid sibling measurements and token usage,
check source identity/nested trace immutability, and require exactly one dispatch
per HTTP request even when reusing a pipeline result. Existing usage/trace tests
are separate regressions; this fixture does not measure real cost or latency.
