# Offline Analyze–Solve–Verify–Tutor retry trajectories

Run with an existing public chain-evaluator JSONL (no API or judge):

```bash
.venv/bin/python -m eval.chain_retry_trajectories path/to/validation.jsonl
```

Python: `summarize_chain_retry_trajectories(records)` or
`summarize_chain_retry_jsonl(path)`. Public evaluator validation rejects duplicate
identities `(split, id, config, mode)`, invalid records and malformed JSON before
diagnostics. IDs stay strings. No existing chain/evaluator contracts are changed.

`pd.DataFrame(result['trajectories'])` is the content-free record table: identity,
observed Solve/Verify counts, ordered verdict sequence, Verify attempts, terminal,
coverage and findings. `pd.DataFrame(result['rows'])` separates split/config/mode.
Record permutation does not change output; trace permutation deliberately does.
Traces are never sorted, deduplicated, or repaired. Neither final_text nor Tutor,
solution text, raw JSON, or raw error messages are exported.

Terminal groups are mutually exclusive, including missing/inconsistent trace,
step/record error, C0/C1 no_verify, unknown_verdict, pass_first,
reject_then_pass, and rejected_at_end. Their counts sum to n_total globally and
within each scope. Precedence is exactly this order, except unknown_verdict is
checked after no_verify and before the three boolean-verdict groups. Step errors
can be inspected separately even when structural inconsistency takes precedence.
Only literal booleans in parsed_json.hop_le are verdicts; missing, malformed,
numeric or string verdicts are unknown, never false. Transport errors override
any surviving verdict. Existing C3 policy markers verify_failed/verify_unknown
are not mistaken for transport errors when consistent with the parsed verdict.

`rejected_at_end` describes one or more observed rejects ending the trace. It is
the structural candidate for exhaustion, **not proof of configured budget use**:
the public record does not carry that budget. `retry_budget_exhausted` is null.
Likewise reject_then_pass is not mathematical rescue, and Verify pass is not
mathematical correctness. The final grade is never used to grade intermediate
Solve calls or infer a verdict. Terminal describes the observed trace, not a
guarantee that omitted calls did not occur.

Coverage is separate: missing/empty/null traces, unknown or mismatching total_calls,
and verify_loops mismatch are findings. Counts of findings and affected records
are distinct and may overlap; they are not terminal groups. Structural findings
include missing Analyze/Solve/Verify/Tutor, invalid objects, attempt mismatches,
continuation after pass/unknown/error, and wrong order. Direct C0/C1 traces have
one solve call and no Verify. Trace coverage completeness means nonempty trace
and matching total_calls, not correct ordering or mathematical validity.

Tests are synthetic only. The 20 real difficult questions, live validation and
prompt changes remain pending; this tool alone does not close those tasks.
