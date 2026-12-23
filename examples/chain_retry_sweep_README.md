# AP189 — paired offline Verify retry-budget sweep

Run from the repository root (no API, key, dataset or provider required):

```bash
.venv/bin/python -m examples.chain_retry_sweep_offline
.venv/bin/python -m pytest tests/test_chain_retry_sweep_offline.py
```

The harness invokes the existing `run_chain` without modifying the chain engine.
It pairs the same seven synthetic IDs across C2/C2-mix and `max_verify_retries`
0, 1, 2: 42 runs, 28 adjacent-budget prefix checks. A budget is the number of
**extra** Solve/Verify pairs; the initial Verify still runs at budget 0.

## Precommitted responses and independent scoring

`fixed_fixture()` locks all potential responses before any run. The fake client
receives only the case schedule, classifies the prompt step, and indexes that
step's occurrence. It never receives a retry budget or accesses `GOLD`. Tier
changes synthetic meters only. Each run starts with a fresh client/ledger.
Full common-prefix prompts, response text, telemetry, attempt and tier must match
across budgets. Fixture and separate scoring hashes accompany output.

Cases cover immediate success, second-attempt repair, third-attempt repair,
perpetual rejection, accepted wrong answer, malformed Verify and empty Solve.
Correctness is exact synthetic answer matching, independent of Verify acceptance.
Errors/failed or missing responses retain error markers and correctness `null`,
not an incorrect-model outcome. The malformed/empty cases inject missing meters;
these are not simulated transport exceptions (AP184 owns that concern).

## Accounting and interpretation

Per-ID/config/budget rows include correctness, `verify_passed`, errors,
`total_calls`, `verify_loops`, tokens, cost and latency. Full ledgers and traces
are retained in the returned Python payload. Every run reconciles these totals
and each trace against the ledger, including tier and feedback delivery.
Cost and latency values are deliberately artificial; real prices remain unknown.
`strict_sum` propagates any missing meter to `null` rather than silently treating
it as zero. Aggregate cost and cost/question therefore remain unknown when any
case is unknown. Accuracy explicitly reports its scored denominator (5/7);
latency p50/p95 are **known-case only** with coverage 5/7, never full-cohort
estimates. Raw rows preserve per-ID comparisons with known telemetry.

The stubborn case demonstrates strictly increasing cost/calls without quality
gain. The false-accept case demonstrates that acceptance is not correctness.
Tests also allow correctness to decrease on a locked alternative schedule;
the harness imposes no monotonic-quality assumption. These are illustrative
mechanisms, not evidence that more retries improve real models.

## Week05 scope

This closes only the **offline harness/analysis** for retry feedback at
week05 line 30, accuracy/cost/latency/Verify-loop trade-offs at line 44 and
the underlying paired data for accuracy-cost plots and Verify-loop histograms
at line 62. It does not close the official experiment checkboxes, generate
production evidence or select a production budget. C0/C1, real gold/val/test,
live calls, measured provider latency/prices and official figures are outside
this task. Existing AP109 trajectories and AP179 feedback mechanisms are not
replaced; this adds the missing paired budget axis.
