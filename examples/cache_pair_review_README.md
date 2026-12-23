# Cache pair preparation/review packet (AP068)

This offline wrapper completes **evidence preparation only** for
`docs/templates/weeks/week05.md:56`. Generating real pairs for 100 questions with
Flash and selecting a real theta remain **not done**. Synthetic generation never
confers a review decision. No dataset, gold, split or evaluator schema is modified.

## Contract and workflow

1. Call `eval.cache_pair_review.build_pair_packet(rows)` with records or a pandas
   DataFrame. Required fields: string `pair_id`, string `base_id`, verbatim
   `base_question`, `query_question`, `proposed_label` (`paraphrase` or
   `number_changed`), and a nonempty JSON `provenance` object. Optional `source`
   and `split` must be nonempty strings if supplied. Preserve leading-zero IDs;
   do not infer IDs with numeric CSV parsing. Missing optional metadata is null.
2. Preserve an untouched trusted packet. `export_pair_packet(packet, new_path)`
   exclusively creates JSON (no overwrite); `load_pair_packet(path)` validates
   strict JSON, identities and hashes. JSON preserves Unicode, negative/decimal
   numbers **inside question strings**, and LaTeX without normalization.
3. Review a deep copy. Change only `review_status`, `confirmed_label`, `reviewer`,
   `comment`. Status defaults to `not_reviewed`; allowed decisions are `confirmed`
   or `rejected`. Both decisions require a named reviewer and nonempty evidence
   comment. A confirmed decision requires an explicit label from the two allowed
   labels, even if unchanged from the proposal. Other statuses require a null
   confirmed label. Reviewers must check semantic equivalence with unchanged
   numbers for paraphrases, or changed numbers **and changed answer** for negatives;
   the wrapper does not establish mathematical correctness or approve gold.
4. `validate_pair_reviews(reference, edited)` compares all immutable evidence by
   pair ID, even if someone recomputed the hashes after editing text. A text,
   provenance or proposed-label correction requires a new packet and fresh review,
   never an in-place review change. Duplicate pair IDs are forbidden. Repeated
   base IDs must have identical base text/source/split. No automatic dedup or split
   creation is performed; upstream grouped-split validation is still required.
5. Supply an embedding mapping keyed by pair ID. Each entry has exactly
   `content_hash`, `base_embedding`, `query_embedding`; hash must match that pair's
   immutable content. Call `to_cache_eval_pairs(reference, edited, embeddings)`.
   **All pairs must be confirmed**; any pending/rejected pair fails the entire
   conversion (no silent filtering). Vectors must satisfy current evaluator rules
   and share a dimension. The explicit adapter outputs only `CacheEvalPair` fields;
   retain the reference/review packet alongside output as its ID/provenance sidecar.
   Default evaluator answer/tier are placeholders, not verified answers or routing
   labels. No API, embedding generation, ingestion replacement or theta selection
   is implemented here.

`content_hash` is SHA-256 over canonical UTF-8 JSON of all immutable fields;
`packet_hash` covers the ordered immutable cases. Review fields are intentionally
excluded so a review can be edited without changing source identity. Hashes are
integrity checks, **not authentication or proof of human review**. A copied review
with a different ID/hash is rejected, but a dishonest reviewer rewriting a matching
identity cannot be detected; retain trusted originals and control review access.

## Minimal synthetic example

```python
from copy import deepcopy
from eval.cache_pair_review import build_pair_packet, to_cache_eval_pairs

reference = build_pair_packet([dict(
    pair_id="001", base_id="0001", base_question=r"Tính $-2.5 + 1$.",
    query_question=r"Giá trị $-2.5 + 1$ là gì?", proposed_label="paraphrase",
    provenance={"origin": "synthetic documentation fixture"},
)])
reviewed = deepcopy(reference)
reviewed["cases"][0].update(
    review_status="confirmed", confirmed_label="paraphrase",
    reviewer="fixture-only", comment="Synthetic demonstration, not real review",
)
embeddings = {"001": dict(content_hash=reference["cases"][0]["content_hash"],
                          base_embedding=[1, 0], query_embedding=[1, 0])}
pairs = to_cache_eval_pairs(reference, reviewed, embeddings)
```

The test suite uses only synthetic fixtures, including decimals, negatives and
LaTeX, and proves adapter JSONL is accepted by the unchanged evaluator loader.
