# AP258 — cache repetition notebook

Open [notebook 84](../notebooks/84_cache_repetition_tradeoff_offline.ipynb) and Run All
with the repository `.venv` Python kernel from the repo root or `notebooks/`.
It imports `examples.cache_repetition_tradeoff_offline.run_example` (AP215) **once**,
using the shared real cache/pipeline with fake generation clients and network/default
client guards. No API key, download, threshold tuning, or live inference is needed.
Fixture SHA-256 is displayed; schedules are deterministic, with no random seed.

Six runs pair cache off/on for low, medium, high repetition, with identical ordered
request IDs within each pair. Summary tables copy the helper's results: requests,
unique questions, repeat fraction, hits, true/false hits, generation count, hit rate,
and both correctness denominators. Paired generations avoided are **not money saved**.
`real_cost_savings_usd`, provider price, aggregate token usage and model latency stay
null/unknown; local host milliseconds in the trace do not measure production latency.

Request-weighted correctness averages over requests. Unique-question-weighted
correctness averages within each question first, then averages equally over question
IDs; it does not deduplicate first/last responses. Cache-on request correctness is
3/5, 3/8, 3/16 while question-weighted correctness stays 2/3. Higher repetition
deliberately overweights a false semantic collision; **synthetic schedules are not a
real traffic distribution** and say nothing about realized monetary savings.

The final cell's `level`, `cache_enabled`, `question_id` selectors filter only the
stored trace. `None` means all, unknown values yield an empty table. Nested traces
are copied so editing a view cannot change the replay. Selected examples default to
`not_reviewed`; no independent human review is implied. Output is bounded to 8 rows.

Unlike AP250 / [notebook 78](../notebooks/78_cache_group_uncertainty_offline.ipynb),
this UI varies repetition and denominators; it does not bootstrap question groups or
produce confidence intervals. Only offline analysis tooling for weeks 5–6 is covered.
Real traffic, real hit/miss model latency, usage/prices and savings remain unmeasured.

Check: `.venv/bin/python -m pytest tests/test_cache_repetition_tradeoff_notebook.py tests/test_cache_repetition_tradeoff_offline.py -q`.
