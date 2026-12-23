# AP070 — record-level simulation/execution reconciliation (offline)

Preparation for **week06:54**, “So số liệu mô phỏng … với số liệu thật”.
This is **not** a simulation versus real proxy result, benchmark, or authorization
to access test data. All test fixtures are synthetic. No live API, runner/resume,
test-once gate, routing labels, or bootstrap implementation is changed.

## Canonical input contract

`eval.simulation_reconciliation.reconcile_simulation_execution(simulation, execution)`
accepts iterables of mappings or pandas DataFrames; returns JSON-compatible tables.
Each side must first be explicitly normalized by the caller:

| Field | Contract |
|---|---|
| `id` | Nonempty string; `001` is not `1`; no coercion/stripping |
| `config_name` | Explicit shared configuration identity, including threshold/model/policy revision where applicable; never inferred |
| `group`, `split`, `mode` | Required nonempty provenance strings; no defaulting |
| `tier` | Optional shared string route vocabulary (e.g. local/flash/pro); missing is not a route change |
| `correct` | Boolean or null/NaN/pd.NA; errors or explicitly empty/missing answer_text override to unknown |
| `cost_usd` | Finite nonnegative USD per-record cost or missing; no inferred pricing or missing=0 |
| `latency_value` | Finite nonnegative number or missing |
| `latency_unit` | `s` or `ms`; converted to seconds for deltas |
| `latency_kind` | `modeled` or `observed_wall_clock` |
| `latency_scope` | Explicit measurement scope shared only when semantics really match |

Latency metadata is mandatory if any latency field is present. Entirely absent
latency stays unknown. Matching unit dimensions alone is insufficient: kind AND
scope must agree, otherwise delta is null with `latency_incompatible`. Different
compatible strata are reported separately, never pooled into one latency mean.

`simulate_router` details provide `tier`, `correct`, `cost_usd`, `split`, and
`model_latency_s` / `replay_plus_router_latency_s`. Select ONE modeled latency
quantity and declare its scope; supply configuration, group and mode from the
experiment manifest. Do not label replay as observed deployment wall-clock.
`run_live_benchmark` logs provide `config_name`, `split`, `tier`, `correct`,
`cost_usd`, `latency_ms`; the latter is observed requester wall-clock including
exceptions, NOT model-only latency. Group/mode must come from the verified
manifest. This module deliberately does not guess missing provenance or load logs.

## Outputs and denominators

Join uses `(config_name, id)`; duplicate keys are rejected even when unmatched.
Group/split conflicts for an ID across either input are rejected; paired mode
conflicts are rejected. Config-only keys are listed with IDs, not silently dropped.
`n_paired` counts configuration/ID pairs, not necessarily distinct questions.
`records` includes every pair; `mismatches` includes pairs with changed values,
unknown metrics, or incompatible latency. Reasons identify observations, not
causal explanations (network/API randomness cannot be inferred here).

Each metric has `n_eligible_pairs`, `n_paired`, and `coverage_of_paired`;
`n_mismatch` counts only comparable values. Means use metric-complete pairs,
direction **execution minus simulation**; correctness is a fraction, cost USD per
eligible pair, latency seconds. Unknown correctness is never an incorrect answer.
`metrics` and `by_config` expose the same denominators. Cost deltas are not total
bills. Exact numeric differences are reported without an implicit tolerance.

```python
from eval.simulation_reconciliation import reconcile_simulation_execution

common = dict(id="001", config_name="router@threshold=.5", group="g1",
              split="val", mode="full", tier="local", correct=True)
sim = dict(common, cost_usd=.01, latency_value=1, latency_unit="s",
           latency_kind="modeled", latency_scope="replay_model_only")
execution = dict(common, tier="flash", cost_usd=None, latency_value=1200,
                 latency_unit="ms", latency_kind="observed_wall_clock",
                 latency_scope="requester_end_to_end")
result = reconcile_simulation_execution([sim], [execution])
# route mismatch, cost_missing, latency_incompatible; no fabricated cost/latency delta
```

No CI is calculated here. For an independently authorized uncertainty analysis,
first select a single reconciled configuration and feed its canonical ID/group,
correctness and cost pairs to `eval.benchmark_paired.compare_paired_benchmarks`
(AP060); never pool repeated configurations as independent IDs.

Validation: `.venv/bin/python -m pytest tests/test_simulation_reconciliation.py tests/test_benchmark_paired.py`.
