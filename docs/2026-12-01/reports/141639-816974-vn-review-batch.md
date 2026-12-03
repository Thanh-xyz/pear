# 141639-816974-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 50 previously uncovered ViMathQA IDs, questions-first.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/141639-816974-vn-review-batch/blind.jsonl), SHA256 `3f91de12b26d01e63b0dd20003d5a9fb4751d7780cfd3e0c357cdb15d1d3fd34`.
- Reference comparison: 48/49 resolved matches; 1 mismatch; 1 unresolved.
- Findings: 3 total — 1 reference-label mismatch candidate and 2 question-content issues. The reference for `vimathqa-vimathqa_train_v1-4377` computes A<B but selects B; `vimathqa-vimathqa_train_v1-4573` lacks the dimensions used in its reference explanation.
- Source question issues: 2; 1 unresolved. No source correction or reference disposition was applied.
- Coverage: 1,736/2,096 VN IDs (ViGSM8K 1000, ViMathQA 540, VNHSGE 196). Remaining: 360.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/141639-816974-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/141639-816974-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/141639-816974-vn-review-batch/review-summary.json)
- [Finding ledger](../../../data/processed/audits/2026-12-01/141639-816974-vn-review-batch/findings.jsonl)

## Limits

- Coordinator-assistant review only; not human or independent statistical review. No model inference, pilot, or label generation was run.
