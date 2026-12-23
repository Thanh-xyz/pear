# C2 all-Pro vs C2-mix — synthetic runtime example (AP133)

Run locally, without API keys or network:

```bash
.venv/bin/python -m examples.chain_mix_policy_offline
.venv/bin/python -m pytest tests/test_chain_mix_policy_example.py tests/test_chains.py -q
```

The example executes **real `run_chain`**, injecting a strict fake client factory.
It never constructs `ChainResult` manually and does not modify runtime/evaluators.
Five common synthetic IDs cover first-pass success, repair after feedback,
retry exhaustion (two retries, three Verify calls), missing telemetry, and a mix
schedule more expensive than all-Pro. Schedules, responses, attempts, metadata,
questions and independent gold answers are declared before either configuration
runs. Canonical JSON SHA-256 identifies the entire fixture; no RNG is used.

The dispatch ledger records actual factory tiers and prompts independently of
runtime trace. Reconciliation checks every scheduled call, step/attempt/tier,
text, metadata, totals, Verify solution context and Solve feedback. Unknown
metadata propagates to totals rather than becoming zero; per-field unknown-call
counts remain available. Tests deliberately corrupt ledger/trace/total fields
to ensure reconciliation rejects drift.

`run_example()` returns full ledger/results, per-run rows, an ID-paired table,
and summaries. `comparison_tables()` preserves nulls with pandas object dtype.
Accuracy uses exact `Đáp án: <independently declared gold>` synthetic answers,
not Verify. A correct answer rejected by Verify and a wrong accepted answer
explicitly demonstrate the distinction. Summary denominators distinguish all
five cases from the four cases with complete cost/latency; means/quantiles use
only those complete cases, never an imputed full-cohort cost. Percentiles use
pandas linear interpolation. Verify-loop totals include all five cases.

**Latency is synthetic response metadata**, not wall-clock measurement or a
real benchmark. Costs are arbitrary fixed synthetic USD amounts, not provider
pricing/billing. Different schedules are stipulated scenarios, not sampled
model abilities; this example proves wiring/accounting only and cannot rank
policies. In particular extra Pro Solve retries can make mix more expensive.
No C0/C1 experiment, real validation/hard-set accuracy, live latency, usage,
price verification, or conclusion of quality advantage is provided. Those
week05 validation/benchmark tasks remain open; no labels, thresholds or shared
tracking files are changed. Existing step-cost evaluators are not duplicated.
