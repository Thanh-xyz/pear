# AP168 — demo response envelope, offline only

`ProxyDemoClient.ask` validates the display response boundary before accessing
metadata. Malformed envelopes raise `ValueError` with fixed messages; the raw
response (which may contain private text) is not included in those messages.

- Response, first choice and its message must be mappings; `choices` must be a
  nonempty list. Only the first choice is consumed. Content must be nonblank text.
- Missing/null `x_router` and `usage` are optional, equivalent to empty mappings.
  Explicit lists, strings, numbers and booleans, including falsy ones, are rejected.
- Missing/null trace becomes `[]`. Otherwise it must be a list of mappings in
  **both** full and hint mode. Invalid containers/elements now raise `ValueError`
  instead of silently discarding malformed hint trace. Empty mappings are allowed.
- Missing token counters, cost and latency remain `None` (unknown), not measured
  zero. Valid usage mappings are copied unchanged over the nullable counter
  defaults. Token-value semantics remain outside this envelope change (AP160).
  Existing missing `cached=False`, mode and model fallback behavior is retained.
- Valid full trace remains intact. Either requested or reported hint still
  requires the public scalar metadata allowlist; nested/private fields are never
  returned in hint trace. Direct trace formatting remains tolerant of malformed
  inputs and does not display internal text. Input responses are not mutated.
- Trace measurements too large for finite arithmetic (for example `10**400`)
  are dropped from public metadata and displayed as `unknown`; raw full-mode
  trace stays unchanged. The formatter accepts Mapping entries (including
  `UserDict`) consistently with the client, in both full and hint mode.

Verification (synthetic transport; default HTTP path and sockets blocked by the
new test module):

```sh
.venv/bin/python -m pytest tests/test_demo_response_envelope.py tests/test_demo_app.py tests/test_demo_hint_trace.py tests/test_demo_numeric_contract.py tests/test_demo_ui_wiring.py
git diff --check
```

This is offline robustness evidence for demo display fields, **not evidence of
real API operation**, model correctness, provider pricing, or server token-usage
validation. No server or live model call is required.
