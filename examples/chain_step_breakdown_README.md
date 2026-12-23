# Chain step breakdown — offline only

Run from the repo root on an existing chain JSONL (no clients or API calls):

```bash
.venv/bin/python -m eval.chain_step_breakdown path/to/synthetic.jsonl
.venv/bin/python -m pytest tests/test_chain_step_breakdown.py tests/test_chain_eval.py -q
```

Python API: `summarize_chain_step_breakdown(records)` or
`summarize_chain_step_jsonl(path)`. Input records follow the existing chain-eval
contract; traces follow `StepTrace` dictionaries. No input mutation. Output
contains no question, response, parsed solution, raw error string, or ID.

## Tables and interpretation

- `rows`: split/config/mode/step/tier; distinct contributing records are separate
  from trace calls. C0 uses solve_zero_shot; C1 uses solve_cot. Failed calls count.
- `scope_rows`: all records in split/config/mode, including missing-trace records.
- `retry_rows`: initial versus logged attempt > 1, within each scope. This is the
  chain Solve/Verify retry loop, not unlogged HTTP retries. Each trace list entry
  counts exactly once, including identical entries and failed attempts.
- `reconciliation`: metric-by-metric record total versus trace sum. Uses
  `math.isclose(abs_tol=1e-9, rel_tol=1e-6)` by default. Missing, empty, or partial
  traces (length != total_calls), absent total_calls, or unknown metric values
  produce `not_checkable`, not `mismatch`. Count discrepancy is exposed separately.

Each metric has call coverage, known subtotal and strict total. No known values
means null subtotal; a measured zero remains zero. Strict totals additionally
require complete trace lists for every contributing record. Coverage concerns
observed calls, not missing calls. Thinking is separate, never added to output.
Latency is **sum of logged call latencies**, never end-to-end wall-clock latency.
Record latency is compared arithmetically, not reinterpreted as wall-clock.

C2-mix convention is Analyze/Verify on aux (normally Flash), Solve on Pro;
the table uses actual logged tier strings, never infers a model or a price.
Compare the Flash Analyze+Verify rows with the Pro Solve rows within the same
scope. Verify overhead includes every round, including failures and retries;
`share_of_scope` is only emitted numerically when the entire cost/latency scope
is known and positive. C3 hint/full remain separate modes. No claim is made
about correctness, quality, causal speedup, hidden transport spend, or live val.

These tables support week05 step-cost/latency and chain-stage inspection;
they do not replace the real validation-run table or constitute a live result.
