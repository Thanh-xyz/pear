# AP429 — PhoBERT temperature numeric boundary (offline)

Constructor validation checks the actual Python float stored by the router, after
conversion. Non-real inputs and Python/NumPy bools are rejected. Conversion
overflow, non-finite converted values and values converted to zero or negative
all raise `ValueError` before any backend, segmenter or logits callback runs.
Positive fractions too small to survive float conversion are invalid, while the
smallest positive float64 (`0x0.0000000000001p-1022`) remains valid.

Synthetic `[-1, 0, 1]` logits at that smallest temperature yield finite independent
sigmoids `[0, 0.5, 1]`: division overflow/saturation is intentional, not invalid
input. No softmax, routing-label or threshold definitions change.

## Regression evidence

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_phobert_router.py tests/test_phobert_temperature_numeric_boundary.py tests/test_phobert_temperature_equivalence_offline.py
git diff --check
```

The boundary module covers 51 invalid-input/backend combinations, the smallest
positive float64, and seven valid numeric temperatures. Invalid constructor tests
count zero backend, segmenter and logits calls for both lazy and injected modes.
The existing equivalence suite checks independent sigmoid and analytic routing
equivalence. Execution results and hashes are recorded in
`data/processed/autopilot/20261222-sol2/artifacts/AP429/report.md`.

This completes only the numeric constructor contract of inference **offline** for
week04:26. It does not complete real CPU checkpoint inference or latency
measurement, does not evaluate checkpoint quality, and does not close simulator
evaluation week04:27. Real-checkpoint latency and quality remain **unknown**.
No checkpoint, tokenizer, network/API, labels or existing notebook is used or
changed by this regression.
