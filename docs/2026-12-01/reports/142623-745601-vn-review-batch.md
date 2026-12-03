# 142623-745601-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 50 previously uncovered ViMathQA IDs, questions-first.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/142623-745601-vn-review-batch/blind.jsonl), SHA256 `14244ac368fca9ee7cfbb3f9b558bfc1d5da2f15846c1313cb7bd2553bf82adf`.
- Blind answers initially: 46/49 resolved matches, 3 assistant mismatches, 1 unresolved. After exact-ID review, all 3 assistant errors were corrected with traces; final resolved comparison is 49/49 matches, 0 assistant mismatch, 1 unresolved.
- Findings: 3 — one non-decisive reference arithmetic error and two question-content issues. For `vimathqa-vimathqa_train_v1-5378`, reference computes 212+10 as 202, but answer ordering is unchanged. `vimathqa-vimathqa_train_v1-5711` asks for dm² while choices/reference use dam²; unresolved.
- Coverage: 1,836/2,096 VN IDs (ViGSM8K 1000, ViMathQA 640, VNHSGE 196). Remaining: 260.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/142623-745601-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/142623-745601-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/142623-745601-vn-review-batch/review-summary.json)
- [Finding ledger](../../../data/processed/audits/2026-12-01/142623-745601-vn-review-batch/findings.jsonl)
- [Post-reference correction trace](../../../data/processed/audits/2026-12-01/142623-745601-vn-review-batch/correction-trace.jsonl)

## Limits

- Coordinator-assistant review only; not human or independent statistical review. No model inference, pilot, or label generation was run.
