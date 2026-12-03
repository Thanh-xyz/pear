# 142034-894656-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 50 previously uncovered ViMathQA IDs, questions-first.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/142034-894656-vn-review-batch/blind.jsonl), SHA256 `453cfd2aa30a20047c7cee18c651a95eac3ab69de5a7b29cb87c08cc7a01d9ab`.
- Reference comparison: 46/48 resolved matches; 2 mismatch; 2 unresolved.
- Findings: 4 total — 2 reference discrepancies (one solution-target mismatch and one extracted-label mismatch) plus 2 question-content issues. The discrepancies are not treated as assistant errors.
- Unresolved: 2 questions because one lacks a matching option and one lacks the chicken weight or figure referenced by its solution. No source correction or reference disposition was applied.
- Coverage: 1,786/2,096 VN IDs (ViGSM8K 1000, ViMathQA 590, VNHSGE 196). Remaining: 310.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/142034-894656-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/142034-894656-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/142034-894656-vn-review-batch/review-summary.json)
- [Finding ledger](../../../data/processed/audits/2026-12-01/142034-894656-vn-review-batch/findings.jsonl)

## Limits

- Coordinator-assistant review only; not human or independent statistical review. No model inference, pilot, or label generation was run.
