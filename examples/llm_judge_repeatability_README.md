# Offline within-judge repeatability (AP233)

Run from repository root (no credentials or provider configuration needed):

```sh
.venv/bin/python examples/llm_judge_repeatability_offline.py --output data/processed/autopilot/20261222-sol2/artifacts/AP233/replay.json
.venv/bin/python -m pytest tests/test_llm_judge_repeatability_offline.py
```

One real `LLMRouter` instance, one fixed judge slot (`flash`), fixed questions,
few-shot content/order and threshold 0.5; only synthetic scheduled responses vary
by explicit `(ID, repeat index)`. Three repeats cover stable ratings, changed ratings
in the same tier, changed tiers, partial parse failure, complete parse failure and
missing telemetry. Each request is routed independently; no majority vote, best
repeat selection, solver calls, or production changes. This threshold is a locked
diagnostic example, not an officially selected threshold.

Unlike AP188 (few-shot order), AP201 (few-shot count), and AP213 (local/Flash
backend comparison), this isolates scheduled within-judge response variation.
The synthetic few-shot fixture and canonical hash helper are reused from AP213;
its backend experiment is not executed.

For each question, all three unordered repeat pairs are compared. Difficulty
agreement includes only pairs with two valid ratings; two parse failures never
count as rating agreement. Routing agreement includes **all executed decisions**,
including fallback to tier 2. Hence stable routing may conceal parsing failure.
Pooled rates sum numerators/denominators across IDs, not averages of per-ID rates.
Pairs sharing a repeat are dependent: these are descriptive rates, not independent
statistical trials, correctness scores, or confidence estimates.

Every call, including parse failures, contributes to router overhead. Each cost
and usage field reports known subtotal, known/unknown counts and strict total;
any missing value makes its strict total null. Synthetic metadata is not measured
network latency or verified provider billing. Thinking usage is wholly unknown.
The JSON includes seed (provenance only; no random sampling), full locked schedule,
questions, few-shot examples, hashes, per-call ledger, prompt hashes, and per-ID
summaries. Execution order is canonicalized only **after** routing; reversing ID
or repeat execution order must leave the artifact equivalent.

Replay demonstrates measurement methodology only. Agreement is neither difficulty
correctness nor routing quality; do not infer instability of any real model.
Week04 R5 live validation and router comparison on real validation data remain
open and require a separately authorized, bounded live contract.
