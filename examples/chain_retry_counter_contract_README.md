# Retry counter contract — AP425

Offline synthetic regression:

```bash
.venv/bin/python -m pytest tests/test_chain_retry_trajectories.py tests/test_chain_retry_counter_contract.py
```

The hypothesized public-boundary defect is **not reproduced**. Both the records
summary and JSONL entry points already invoke `eval.chain_eval._validate_record`,
which accepts only exact nonnegative integers or null for `total_calls` and
`verify_loops`. Booleans, integral floats, negative integers and strings raise
`ValueError` before a trajectory or coverage result is returned. Tests exercise
these public boundaries, without weakening validation or calling `_diagnose`
directly. No production code or output fields are changed.

Valid integers are compared against observed trace counts. Integer mismatches
are findings, not terminal overrides. Missing/null `total_calls` produces
`total_calls_unknown`, `total_calls_match=null` and incomplete coverage;
integer mismatch produces `total_calls_mismatch` and `total_calls_match=false`.
Missing/null `verify_loops` remains permitted optional metadata, not a mismatch.
Coverage means that a nonempty trace list matches valid `total_calls`; it is not
a certificate for every optional counter, step order or mathematical result.

Coverage includes C0, C2 and C3 trajectories, preservation of records,
permutation invariance and strict JSON serialization. Verify is not ground
truth. `rejected_at_end` remains an observed terminal, never evidence of retry
budget exhaustion. These tests do not close official live-run week05 metrics.
