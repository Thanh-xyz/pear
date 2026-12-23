# Offline self-consistency outcomes

`eval.self_consistency_outcomes.analyze_self_consistency_outcomes(traces, correctness)`
reuses `analyze_self_consistency_trace`; it does not change cascade policy or normalize
answers. No CLI, file loading, model API, ledger or gold access occurs in the helper.
Missing new modules in the brief are intended deliverables, not required inputs.

## Explicit contract

Both inputs are sequences of mappings, with exact, nonempty **string** `id`, `split`,
`scope`, positive integer `k`, `min_votes` (threshold <= k). Leading zeros in IDs
are retained; nothing is coerced or stripped. Use a scope naming the exact run,
dataset revision and other configuration (model, prompt, temperature, etc.). The
helper cannot authenticate an upstream declaration. Different runs/configurations
for the same ID must have different scope strings. A `(scope,id)` declaring multiple
splits or voting configurations, within or across inputs, is rejected as ambiguous.

Trace envelope: these five keys plus `result` (unaltered cascade result).
Observation: the five keys plus `observation="final_answer"`, `final_answer`
(exact trace answer, string or None), `final_tier` and `correctness` (bool or None).
An observation must already describe **that final answer**, not a reference model,
an intermediate vote, or another attempt. No judging is performed. Supplied unknown
and no matching observation remain distinct (`matched_correctness`), both unknown.
Malformed/duplicate/conflicting inputs or invalid traces raise ValueError, including
unmatched malformed observations; no partial report is silently accepted.

```python
from eval.self_consistency_outcomes import analyze_self_consistency_outcomes
key = dict(scope="synthetic-v1", id="001", split="synthetic", k=3, min_votes=2)
# result is an existing run_self_consistency_cascade output, not generated here.
report = analyze_self_consistency_outcomes(
    [{**key, "result": result}],
    [{**key, "observation": "final_answer", "final_answer": result["answer"],
      "final_tier": result["final_tier"], "correctness": False}],
)
```

## Output and denominators

`rows` retains every valid trace (left join); `unmatched_traces` and
`unmatched_correctness` enumerate exact keys from both inputs. Orphan observations
are not part of accuracy. `summary` and `by_scope_final_tier` give trace/consensus/
Pro fallback counts, true/false/unknown, observed-final accuracy and its known-only
denominator. `consensus_wrong_rate` uses only consensus rows with known correctness,
not every consensus row. No correctness for individual votes is inferred.

Latency/cost sum **all invoked tiers** per final path, once per trace. Unknown
metadata keeps totals None, with known subtotals and unknown-call counts; observed
zero stays zero. Finite aggregate overflow is rejected. These are metadata, not
wall-clock/billed measurements. Unknown correctness does not remove telemetry.

Synthetic reference: 5 traces, 4 consensus, 1 Pro fallback; correctness 1 true,
2 false, 2 unknown, known denominator 3. Consensus wrong 1/2 known (not 1/4).
One unanimous consensus is wrong; one Flash majority is correct. One observation
is orphaned. Reference latency 12s, cost .24 synthetic USD across 24 calls.
Tests also reject an invalid trace and exercise unknown metadata/custom k.

Run `.venv/bin/python -m pytest tests/test_self_consistency_outcomes.py tests/test_self_consistency_diagnostics.py -q`.
AP127 artifacts contain the fixed inputs, their SHA-256, output JSON and pandas CSVs.
This closes offline tooling only for week04:39/:44. **Real val/sample-200 accuracy
and real cumulative latency remain unmeasured**; week04:41 remains open.
