# Normalized-question upsert (AP173)

`SemanticCache.put` replaces the active entry keyed by
`normalize_math_text(question)` (case and whitespace normalization, not a claim
of mathematical equivalence). `len(cache)` counts active normalized questions,
not writes. Answer, tier, question spelling, numeric signature, embedding and
metadata are replaced together; metadata is not merged and defaults to `{}`.

Both exact and semantic indexes point only to current entries after publication.
Changing an embedding removes its old semantic neighborhood. `embedding=None`
uses the configured encoder; with no encoder, replacement is exact-only and
removes its prior semantic row. A later upsert may add the embedding again.
Dimensions must match the currently published semantic matrix, including when
replacing its sole row. Once all semantic rows are removed, a new dimension is
allowed. Encoder, validation or allocation failures publish no partial update.

Copy-on-write snapshots and the existing lock are preserved: a lookup that
captured the old snapshot before upsert may finish with the old entry. New
lookups after publication use the new state. Concurrent writers serialize
publication under the lock, not encoder invocation; there is no single-flight
inference. Returned entries remain caller-read-only by contract.

Run offline regressions:

```sh
.venv/bin/python -m pytest -q tests/test_cache_upsert.py tests/test_cache.py tests/test_cache_consistency.py tests/test_cache_attached_numbers.py
```

Fixed synthetic vectors make stale selection deterministic (old cosine 1,
replacement cosine 0.8, threshold 0.75). Tests cover payload replacement,
changed/removed/restored embeddings, unaffected neighbors, encoder and dimension
failures, and a reader retaining an earlier snapshot. These are code-correctness
evidence for week05:55 only; they do not establish real pair hit-rate, model
quality or real latency (week05:56,58 remain unaccepted). No API or dataset is
used; real hit-rate and latency are unknown.
