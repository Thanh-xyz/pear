# AP213 — paired router disagreement (offline only)

Run from the repository root:

```bash
.venv/bin/python examples/llm_judge_backend_disagreement_offline.py --output data/processed/autopilot/20261222-sol2/artifacts/AP213/comparison.json
.venv/bin/python -m pytest tests/test_llm_judge_backend_disagreement_offline.py -q
```

Two independent `LLMRouter` instances use injected, prompt-keyed synthetic clients
labelled local and Flash. No default client, provider configuration, credentials,
network, model inference or solver calls are needed. The prompt builder, two
synthetic few-shot examples, their order, questions and threshold (0.5) are fixed.
Six unique IDs each receive exactly one request per backend. The manifest hashes
the full questions, few-shot examples and predetermined response schedules.
Per-request prompt and response hashes are included in independent ledgers.

`paired` is the ID-joined table: left=local, right=Flash by default. It contains
difficulty, **actual threshold-routed tier**, valid parse/parse error, fallback,
client error, tokens, cost and latency for each side. Tier indices retain runtime
semantics (0 local, 1 Flash, 2 Pro); the judging backend is not the chosen tier.
Display-name changes do not change schedules. Reverse/rotated ID order cannot
change the joined result. Output is strict JSON; missing telemetry stays null.

`comparison` separates the all-ID actual-tier matrix (denominator 6) from valid
rating-pair tier and difficulty matrices (denominator 4). Matrix rows are left,
columns right. Fixtures cover equal ratings, unequal ratings selecting the same
tier, unequal tiers, one-sided parse failure and both-sided parse failure.
Both fallbacks selecting tier 2 count in the all-ID operational tier matrix,
**not** as agreement between valid difficulty ratings. Here valid difficulty
agreement is 2/4; tier disagreement is 1/6 overall and 1/4 on valid pairs.

`overhead_by_backend` is separate from decision comparison. Costs and latency
are arbitrary synthetic response metadata, **not** measured wall-clock latency,
provider prices, billing or a local/Flash performance benchmark. One ID has
unknown usage/cost/latency on both sides; strict total cost is null even though
known subtotals are available. Parse failures can still consume known overhead.
There is no gold label, accuracy, correctness estimate or best-backend ranking.

This closes only the offline comparison-tool subcriterion of week04:34–35.
A real validation run remains open: it needs a separately authorized, bounded
provider/endpoint/model/data/cost contract, identical frozen prompts and ID scope,
real request-local telemetry, recorded model/config revisions and independent
correctness evidence. Synthetic agreement cannot justify backend selection.
