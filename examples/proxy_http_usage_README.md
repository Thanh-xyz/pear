# HTTP token usage contract (AP160)

`POST /v1/chat/completions` treats an injected pipeline's `tokens_in` and
`tokens_out` as untrusted metadata. At the HTTP boundary, each count is kept
only when it is a non-negative Python `int`, excluding `bool`. Missing values,
`None`, negative integers, **all floats** (including `0.0`, NaN and Infinity),
strings, lists and dictionaries become JSON `null`; nothing is coerced.

`usage.total_tokens` is the sum only when both counts are valid. Examples:

| Pipeline counts (input, output) | HTTP usage (prompt, completion, total) |
| --- | --- |
| `15, 6` | `15, 6, 21` |
| `0, 0` | `0, 0, 0` |
| `None, 7` | `null, 7, null` |
| `True, "4"` | `null, null, null` |
| `NaN, 0` | `null, 0, null` |

Normalization prevents malformed token metadata from breaking JSON responses
or fabricating totals. It **does not prove provider usage or billing accuracy**,
reconcile reasoning tokens, determine prices, or modify pipeline/store/client
accounting. Unknown usage remains distinct from a measured zero. Other telemetry
fields are outside this change. Hint trace allowlisting remains unchanged.

## Offline verification

```bash
.venv/bin/python -m pytest tests/test_proxy_http_usage_contract.py tests/test_proxy_app.py tests/test_proxy_openai_compat.py tests/test_proxy_hint_trace.py tests/test_proxy_stream_contract.py -q
git diff --check
```

The new tests inject only a fake pipeline, exercise in-process ASGI HTTP 200
responses and strict JSON, forbid external HTTP/socket connections, check both
token positions, and verify hint trace privacy and non-mutation. Four optional
OpenAI SDK cases use `httpx.ASGITransport`, a dummy key and no network; they skip
explicitly if `openai` is not installed (do not install it for this task).
An SDK skip is **not** completion of the real SDK/provider integration checklist.
