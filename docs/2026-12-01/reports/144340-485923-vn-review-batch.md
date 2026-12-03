# 144340-485923-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 50 previously uncovered ViMathQA IDs, questions-first.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/144340-485923-vn-review-batch/blind.jsonl), SHA256 `d6532bf4e1d64ccb99834590e2877ab507eb8605fec02c4eeef78ad016fb9339`.
- Blind answers initially: 47/50 exact label matches and 3 discrepancies. Two assistant option-letter errors were corrected; final ledger has49/50 exact label matches and1 reference label/explanation mismatch.
- Finding: `vimathqa-vimathqa_train_v1-4577` reference gold extracts D while its explanation gives 5/1000 (choice C); blind answer C is mathematically correct. No source correction applied.
- Coverage: 2,036/2,096 VN IDs (ViGSM8K 1000, ViMathQA 840, VNHSGE 196). Remaining: 60.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/144340-485923-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/144340-485923-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/144340-485923-vn-review-batch/review-summary.json)
- [Finding ledger](../../../data/processed/audits/2026-12-01/144340-485923-vn-review-batch/findings.jsonl)
- [Correction trace](../../../data/processed/audits/2026-12-01/144340-485923-vn-review-batch/correction-trace.jsonl)

## Limits

- Coordinator-assistant review only; not human or independent statistical review. No model inference, pilot, or label generation was run.
