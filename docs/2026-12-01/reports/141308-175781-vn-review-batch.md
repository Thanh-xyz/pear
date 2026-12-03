# 141308-175781-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 50 previously uncovered ViMathQA IDs, questions-first.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/141308-175781-vn-review-batch/blind.jsonl), SHA256 `09ec720be0ef53d878d9d1f9493c3a533e338bf299c0dd8b63a25ddecf6928b1`.
- Reference comparison: 49/49 resolved matches; 0 mismatch; 1 unresolved.
- Findings: 3 question-content issues. `vimathqa-vimathqa_train_v1-3760` repeats II in a Roman numeral sequence; `...-3824` gives lateral area in cm³ instead of cm²; `...-4147` has malformed comparison text and remains unresolved. No source correction applied.
- Coverage: 1,686/2,096 VN IDs (ViGSM8K 1000, ViMathQA 490, VNHSGE 196). Remaining: 410.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/141308-175781-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/141308-175781-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/141308-175781-vn-review-batch/review-summary.json)
- [Finding ledger](../../../data/processed/audits/2026-12-01/141308-175781-vn-review-batch/findings.jsonl)

## Limits

- Coordinator-assistant review only; not human or independent statistical review. No model inference, pilot, or label generation was run.
