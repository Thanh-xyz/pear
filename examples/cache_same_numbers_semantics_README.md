# Same numbers, different semantics — AP236 (offline)

Run from the repository root:

```bash
.venv/bin/python -m examples.cache_same_numbers_semantics_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP236
.venv/bin/python -m pytest tests/test_cache_same_numbers_semantics_offline.py
```

Uses production `src.cache.SemanticCache`, a synthetic lookup encoder in four
dimensions, and predeclared θ=0.95. No fitting, threshold search, model/API calls,
production changes or learned paraphrases. Handwritten Vietnamese controls retain
the ordered numeric signature `3, 8` (stronger than merely the same number set):
addition paraphrase, addition→multiplication, smaller→greater, explicit negation,
and a low-cosine relevant paraphrase. A separate number-change control uses `3, 9`.

Each query declares a set of relevant entry IDs (JSON lists), including the empty
set when no stored entry is relevant. Relevance is a handwritten task-equivalence
oracle, not similarity, truth-value agreement or answer equality. All entries
deliberately have the same opaque answer. No product, reversed-relation or negated
entry is stored, so reusing their base entries is wrong. Misses include both safe
abstentions and a deliberately unrecognized relevant paraphrase.

| Number guard | Correct-entry hits | Wrong-entry hits | Misses | Precision |
|---|---:|---:|---:|---:|
| off | 1 | 4 | 1 | 1/5 |
| on | 1 | 3 | 2 | 1/4 |

Each semantic row has denominator **6 queries**. Precision is correct-entry hits
divided by all semantic hits; it is null if there are no hits. Exact normalized
lookups have a **separate** table of three controls per guard and never inflate
semantic precision. The number guard blocks the changed-number control, but all
three semantic negatives still hit with the guard on. These outcomes were
constructed, not sampled: **they do not estimate a real-world false-hit rate**,
recommend a deployment threshold, or assess a real encoder. Correct relevance
sets still require independent human review before real benchmark use.

Outputs: canonical `fixture.json`, `results.json`, `rows.csv`, `observations.csv`,
and `exact_controls.csv`. The fixture hash is SHA-256 of UTF-8 canonical JSON
(sorted keys, compact separators, no trailing newline). JSON reload rebuilds a
fresh in-memory cache; it is not cache persistence. Tests verify round-trip,
input nonmutation, repeatability, oracle independence, number preservation,
guard controls and network blocking. Usage/cost remain null (not measured).
