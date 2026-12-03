# 144731-670728-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 50 previously uncovered ViMathQA IDs, questions-first.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/144731-670728-vn-review-batch/blind.jsonl), SHA256 `2dde79b0e977df21d0f761a75a3bc64da3902ca6f12ad01a575f8bfbd1d51ba4`.
- Blind answers initially: 47/49 resolved matches and 2 assistant errors. Both were corrected with exact-ID traces; final resolved comparison is 49/49 matches, 1 unresolved.
- Finding: `vimathqa-vimathqa_train_v1-5171` is missing the values/sequence; the reference supplies a calculation not contained in the prompt. It remains unresolved. No source correction was applied.
- Coverage: 2,086/2,096 VN IDs (ViGSM8K 1000, ViMathQA 890, VNHSGE 196). Remaining: 10.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/144731-670728-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/144731-670728-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/144731-670728-vn-review-batch/review-summary.json)
- [Finding ledger](../../../data/processed/audits/2026-12-01/144731-670728-vn-review-batch/findings.jsonl)
- [Correction trace](../../../data/processed/audits/2026-12-01/144731-670728-vn-review-batch/correction-trace.jsonl)

## Limits

- Coordinator-assistant review only; not human or independent statistical review. No model inference, pilot, or label generation was run.
