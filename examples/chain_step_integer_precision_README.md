# AP456 — exact offline chain telemetry accounting

This supplements **docs/templates/weeks/week05.md:44** with offline accounting
evidence only. The real difficult-validation chain runner, measured accuracy,
cost/latency, Verify rounds and label-3 analysis remain **not accepted/closed**.
No validation/test dataset or live model is run by this example; synthetic records
with `split="val"` are fixtures, not validation measurements. Real usage, price
and latency remain **unknown** here.

## Reproduce offline

From the repository root:

```bash
.venv/bin/python -m pytest tests/test_chain_step_breakdown.py tests/test_chain_step_integer_precision.py -q
.venv/bin/python -m py_compile eval/chain_step_breakdown.py
git diff --check
```

## Accounting contract

- Input, output and thinking token subtotals use integer addition, never float
  accumulation. Two valid call counts `2**53` and `1` yield the exact integer
  `9007199254740993` in scope, step/tier and retry tables. Thinking tokens stay
  separate: they are **not** added to output tokens.
- Per-record reconciliation compares token counts with **exact integer equality**.
  A one-token discrepancy is a mismatch even above `2**53` and regardless of
  `abs_tol`/`rel_tol`. Cost and latency alone retain `math.isclose` tolerances.
- Missing tokens preserve an exact known subtotal, observed-call coverage and
  `strict_total=null`; absent/partial trace lists also invalidate strict totals.
  Unknown record/trace totals mean `not_checkable`, not mismatch or zero.
- Cost/latency use compensated floating-point summation. If finite terms overflow
  the floating-point range, accounting raises `ValueError` naming `cost_usd` or
  `latency_s`, rather than leaking `OverflowError` or returning Infinity.
- Logged per-call latency is additive accounting, **not** end-to-end wall-clock
  latency. Retry means logged `attempt > 1`, not hidden transport retries.
- Shared record/identity validation is reused without computing an unrelated
  chain-wide summary first. No shared evaluator/client/runtime pins are modified.
- Tests check trace-level reconciliation, step/tier and retry provenance,
  missingness, independent token metrics, input immutability and strict JSON
  serialization (`allow_nan=False`). Existing ordinary-data tests remain required.

Python integers serialize exactly in JSON text. Consumers using JavaScript Number
must preserve large integer literals with an integer-aware parser; a float-only
downstream reader can still lose precision.
