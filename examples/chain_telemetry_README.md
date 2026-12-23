# Chain telemetry contract (AP113, offline)

`src/chains/chain.py` normalizes telemetry when receiving each dict/object response:

- `input_tokens`, `output_tokens`, `thinking_tokens`: non-negative Python integers
  only; booleans, strings and floats (even `1.0`) are unknown (`None` / JSON `null`).
- `cost_usd`, `latency_s`: finite non-negative int/float measurements, converted
  safely to floats. Unrepresentable measurements are unknown. Explicit zero is valid.
- Missing fields stay unknown. `extra.usage_missing is True` overrides all token
  counts; it does not invent a cost or overwrite an explicitly reported cost.
- A missing/invalid component makes only its corresponding total unknown. Finite
  individual measurements whose sum overflows also produce an unknown total.
  Integer token totals remain exact; thinking tokens are not added to output tokens.
- Telemetry normalization does not set content errors, change dispatch or retries,
  override Verify, or open the Tutor gate. Original text and parsed content remain.
- The proxy reuses the overflow-safe sum helper. Proxy latency remains measured
  wall-clock time, not the sum of provider-reported durations.

Regression command (injected clients, network forbidden in the AP113 tests):

```sh
.venv/bin/python -m pytest tests/test_chain_telemetry_contract.py tests/test_chains.py tests/test_chain_step_failures.py tests/test_chain_analyze_contract.py tests/test_proxy_pipeline.py tests/test_proxy_router_accounting.py
```

This closes the **offline implementation** of week05 trace/accumulation only.
It does not certify provider measurements, pricing, live inference or benchmark
quality; unmeasured real-provider usage/cost/latency remain **unknown**. The tests
also serialize engine results with `json.dumps(..., allow_nan=False)`; this contract
concerns engine-produced telemetry, not arbitrary mutation of public dataclasses.
