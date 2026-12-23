# Retry budget: validation offline (AP144)

`run_chain(max_verify_retries=...)` accepts nonnegative `numbers.Integral`
values (Python `int` and, for example, NumPy integer scalars), but rejects
`bool`. Accepted values are normalized to Python `int` before arithmetic;
there is no arbitrary cap. Floats, including `2.0`, NaN and infinities,
strings, negative integers and other non-integral types raise `ValueError`
containing `max_verify_retries`, before client construction or generation.
Validation also applies to C0/C1, which do not use Verify.

The default remains 2 retries. Budgets 0/1/2 allow at most 1/2/3
Solve/Verify pairs after Analyze. A positive Verify stops retries early;
C3/C3-mix call Tutor only after Verify passes. Token/cost/latency accounting
continues to aggregate actual traces; unknown telemetry remains unknown.

Run the offline regression suite from the repository root:

```sh
.venv/bin/python -m pytest tests/test_chain_retry_budget.py tests/test_chains.py tests/test_chain_step_failures.py tests/test_chain_invocation_isolation.py tests/test_run_chains.py
```

These deterministic mock tests validate inputs, control flow and telemetry.
They are **not an evaluation of retry effectiveness**, model answer quality,
real provider usage, pricing or live latency. No API credentials or live
model calls are needed. Runner/resume behavior and JSON schemas are unchanged.
