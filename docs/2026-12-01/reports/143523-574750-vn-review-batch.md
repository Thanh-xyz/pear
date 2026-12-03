# 143523-574750-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 50 previously uncovered ViMathQA IDs, questions-first.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/143523-574750-vn-review-batch/blind.jsonl), SHA256 `020b434f66db860d1769bb0c028b5bc876dc24d827c68369223a5ecd17d7441c`.
- Blind answers initially: 49/50 matches and 1 assistant option-selection error. After exact-ID review, final comparison is 50/50 matches; 1 post-reference correction recorded.
- Source question issues: 0; mismatch is tracked separately and is not treated as a wrong source gold.
- Coverage: 1,936/2,096 VN IDs (ViGSM8K 1000, ViMathQA 740, VNHSGE 196). Remaining: 160.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/143523-574750-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/143523-574750-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/143523-574750-vn-review-batch/review-summary.json)
- [Correction trace](../../../data/processed/audits/2026-12-01/143523-574750-vn-review-batch/correction-trace.jsonl)

## Limits

- Coordinator-assistant review only; not human or independent statistical review. No model inference, pilot, or label generation was run.
