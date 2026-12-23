# Synthetic self-consistency budget matrix (AP102)

Run offline from the repository root:

```bash
.venv/bin/python -m examples.self_consistency_budget_offline
.venv/bin/python -m pytest tests/test_self_consistency_budget_example.py tests/test_self_consistency_diagnostics.py tests/test_cascade_router.py
```

The import-safe `run_example()` returns JSON-compatible results without writing
files. It calls the existing `run_self_consistency_cascade`, then the existing
trace diagnostic helper; it does not implement another voting algorithm.
No client, credentials, API, held-out labels, or runtime pins are used.

## Fixed synthetic inputs

Five ordered scenarios are replayed for `(k, min_votes)` = `(2,2)`, `(3,2)`,
`(3,3)`: local consensus, Flash escalation, Pro fallback without consensus,
empty local votes with partial Flash metadata, and a threshold-sensitive case.
For each scenario/tier, configurations consume prefixes of the same fixed
response list; counters reset for each cell. There is no randomness, so no seed
is needed. `input_sha256` hashes canonical JSON of the full fixture including
configs, ordered outputs, synthetic measurements and missing-measurement rule.
Every output row is explicitly synthetic. There are no correctness labels.

Synthetic per-call `(cost_usd, latency_s)` are local `(.001,1)`, Flash `(.01,2)`,
Pro `(.1,4)`. These are invented units expressed in the telemetry schema,
**not provider prices, bills, measured runtime, or network latency**.
The first Flash call of the empty-vote scenario lacks both measurements.
Its calls still count; totals remain `null`, while `known_*` records the partial
sum and `unknown_*_count` records the missing calls. Known sums are not complete
budgets. Zero calls to an unvisited tier is an observed count, not missing data.

## Hand-calculated cross-configuration comparison

| k/min_votes | local/Flash/Pro calls | Total calls | Known synthetic cost USD | Known synthetic latency s |
|---|---|---|---|---|
| 2/2 | 10/6/2 | 18 | .260 | 28 |
| 3/2 | 15/9/3 | 27 | .395 | 43 |
| 3/3 | 15/12/3 | 30 | .425 | 49 |

All three configuration-level cost/latency totals are `null`: each has one
missing cost and one missing latency measurement. Each scenario row also gives
its final tier, acceptance reason, per-tier/total calls and cumulative telemetry
over **all** dispatched calls, not just the final accepted tier. The cascade
samples the entire k-sized batch even if early responses already agree.

On this fixture, increasing k from 2 to 3 at min_votes=2 adds nine calls;
raising min_votes from 2 to 3 at k=3 moves the threshold-sensitive scenario
from local to Flash and adds three calls (known cost +.030, latency +6).
This illustrates budget sensitivity only. More votes or consensus do **not**
establish mathematical correctness, and Pro fallback is not a correctness
judgment. This example neither chooses deployment settings nor changes any
threshold, tier, routing label, or runtime configuration. Validation and real
accuracy/cost/latency trade-offs remain separate, unperformed work.
