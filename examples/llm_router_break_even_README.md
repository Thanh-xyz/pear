# AP326 — offline total-cost break-even

Run from repository root:

```sh
.venv/bin/python -m examples.llm_router_break_even_offline
.venv/bin/python -m pytest tests/test_llm_router_break_even_offline.py
```

No network, model configuration, credentials, real prices or dataset are used.
All IDs, responses, token usage, latency and USD/call prices are synthetic.
`LLMRouter` actually parses and routes with injected fake clients and threshold
0.5; neither its threshold nor any real price configuration is edited.
Local and Flash solve calls both cost 1; Pro costs 2; difficulty rating costs
0.25 per request. These deliberately large, binary-exact amounts are **not**
provider pricing. Each scenario has eight requests, one failed cheap solve
followed by one additional Pro call, and two router failures (one parse error,
one client error) that directly select Pro. Router failures are not accuracy
labels. Their direct Pro solve is counted once under solver, never again under
fallback. Fallback means an additional solve after a failed cheap solve.

## Independent cost model

Let N be requests, q the fraction **attempting** a cheap solve, f the fraction
of all requests requiring an additional Pro solve, r rating cost, C cheap cost
and P Pro cost. Under the fixed per-call fixtures:

- Always Pro baseline: `B = N*P`.
- Adaptive: `A = N*r + N*q*C + N*(1-q)*P + N*f*P`.
- Savings: `B-A = N*[q*(P-C) - r - f*P]`.
- Break-even: `q* = (r + f*P)/(P-C)`, provided `P > C`.

Here f=1/8, so q*=1/2. The three deterministic scenarios have:

| Cheap attempts | q | Router | Solver | Extra fallback | Adaptive | Baseline | Savings |
|---|---|---|---|---|---|---|---|
| 2/8 | .25 | 2 | 14 | 2 | 18 | 16 | -2 |
| 4/8 | .50 | 2 | 12 | 2 | 16 | 16 | 0 |
| 6/8 | .75 | 2 | 10 | 2 | 14 | 16 | +2 |

These are paired counterfactual costs on identical synthetic IDs, not two live
executions. Ledger roles `router`, `solver`, `fallback`, `baseline` record every
fake generate call by ID. Baseline is not included in adaptive cost. Per-ID
totals and role totals reconcile to that ledger. No fallback call has a known
zero cost unless it was absent. Missing usage or one missing call cost leaves
the corresponding total and savings null; `unknown_calls` records coverage.
The reported break-even is a **fixture-model prediction**, even when injected
telemetry is incomplete; unknown savings are never inferred from that formula.

Tests calculate the formula independently of the example's summation helper,
check both cheap tiers, direct Pro and extra fallback call counts, and block
network/default-client use. The model assumes equal cheap-tier prices and fixed
call lengths; variable tokens, retries, quality, caches and empirical fallback
rates require a separate authorized evaluation.

## Week04 scope

This supports [week04 line 34](../docs/templates/weeks/week04.md#L34): account
for the extra difficulty-rating API call's cost, not merely solver savings.
It complements AP101's router backend overhead comparison; it does not repeat
the local/Flash comparison in week04 line 35. The 0.5-second response latency
is only a synthetic field, **not measured real router latency**. Real price,
latency, usage, quality and val savings remain unknown. **The real-val checkbox
is not closed**; no templates or held-out data are changed by this harness.
