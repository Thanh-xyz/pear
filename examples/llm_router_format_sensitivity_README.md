# Difficulty response-format sensitivity — offline only (AP192)

Run from the repository root:

```sh
.venv/bin/python -m examples.llm_router_format_sensitivity_offline
.venv/bin/python -m examples.llm_router_format_sensitivity_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP192
.venv/bin/python -m pytest tests/test_llm_router_format_sensitivity_offline.py -q
```

This is a **mechanism check, not robustness of a real model**. Six synthetic IDs
are replayed at the same fixed verification threshold (0.5), same questions and
production default prompt/examples through real `LLMRouter.route_with_telemetry`.
The injected client returns the standard valid response, truncated JSON, duplicate
keys (even identical values), string-valued difficulty, or valid text with a client
error. Exactly 6 × 5 = 30 fake generate attempts are asserted; no solver, API,
dataset labels, threshold search, parser changes or deployment prompt changes.

Outputs: request-local observations, all nine standard-tier × variant-tier cells
per intervention (tiers 0/1/2 = Local/Flash/Pro), separate parse/client/fallback
counts, ID-paired observed correctness coverage, and per-field overhead coverage.
Fallback is counted even when the standard route was already Pro; a Pro route is
not by itself evidence of fallback.

`CORRECTNESS` is a separate explicit synthetic per-ID/per-tier observation table,
never visible to the response factory. It includes both improvement and degradation
on fallback, and one missing Pro observation. Pairwise comparisons include only
IDs with both selected-tier outcomes observed. Missing is not incorrect; outcomes
are not derived from difficulty, response validity or routing labels. These are
toy observations, not newly measured solver predictions or accuracy estimates.

Only the first ID in each condition has invented, explicitly known metadata:
10 input, 2 output, 0 thinking tokens, $0.001, and 0.02 s. Every other observation
retains `null`; known subtotals never replace incomplete strict totals. These
figures are not provider billing, network latency or tokenization measurements.
Router overhead excludes solver calls, Python harness time and downstream retries;
real overhead/cost/model robustness remain unknown. JSON exports preserve nulls;
hashes bind the synthetic fixture and separate correctness table.

Week 4 closeout scope: offline fallback and overhead accounting subsection only.
This does **not** close the real-validation run, calibrate heuristic probabilities,
select a threshold, or establish a failure rate for any deployed model.
