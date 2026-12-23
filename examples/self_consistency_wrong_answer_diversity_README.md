# Wrong-answer identity under independent votes — AP516 / week04

Synthetic mechanism analysis, **not real cascade accuracy or a policy recommendation**.
No network, model, dataset, cost, latency, or production configuration is used/changed.
Run from repository root:

```bash
.venv/bin/python -m examples.self_consistency_wrong_answer_diversity_offline
.venv/bin/python -m pytest tests/test_self_consistency_wrong_answer_diversity_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/self_consistency_wrong_answer_diversity_offline.ipynb
```

Each of three votes independently draws from the same categorical distribution.
Gold is the predeclared normalized string `42`. Concentrated: `42:3/5, 10:2/5`;
dispersed: `42:3/5, 10:1/5, 20:1/5`. These numeric labels do not collide under
the current normalizer. The correctness indicators have the identical IID
Bernoulli(3/5) joint distribution in both conditions, not just equal marginals.
Only wrong-answer identity changes. This is not the correlated-errors,
normalization, or tie-order experiment. There cannot be a threshold-reaching tie
with k=3 and min_votes=2.

The shared example enumerates every ordered triple: 8 versus 27 rows. Each row
has its exact rational **product** probability (rows are not equiprobable).
Every decision calls production `majority_consensus` and is checked against a
simple count witness on the canonical labels. No helper source is edited.
The notebook imports the shared example, prints all 35 synthetic triples with
weights, and plots their aggregated mass. Manual review status is `not_reviewed`.
No RNG is needed (seed=null); fixture SHA-256 is printed for reproducibility.

| Condition | P(accept correct) | P(accept wrong) | P(escalate) |
|---|---:|---:|---:|
| Concentrated | 81/125 = .648 | 44/125 = .352 | 0 |
| Dispersed | 81/125 = .648 | 26/125 = .208 | 18/125 = .144 |

All three probabilities use **all independent three-vote trials** as denominator,
not accepted trials or the number of enumerated rows. Their rational sums equal
one exactly; floating-point comparison tolerance is 1e-12. For p=P(correct),
P(accept correct)=3p²−2p³. For each wrong identity with unconditional mass q,
its majority mass is 3q²−2q³; summing over wrong identities gives P(accept wrong).
The remaining mass escalates. Here fragmentation moves .144 probability from
wrong local acceptance to escalation without improving correct local acceptance.
Downstream rescue, final accuracy, billing and real model behavior are unknown.
This does not justify changing k/min_votes/temperature or completing real cascade
evaluation. Independent synthetic votes need not model actual model generations.
