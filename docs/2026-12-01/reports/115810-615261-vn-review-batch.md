# 115810-615261-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 20 previously uncovered IDs: 10 ViGSM8K + 10 ViMathQA.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/115810-615261-vn-review-batch/blind.jsonl), SHA256 `b11152fb06ce88d5908bb6216751786e18bdf5db55ad1fc3587a3553b096f673`.
- Reference comparison: 19/20 matches; 1 mismatch/finding. The finding is `vigsm8k-train-5410`: the question asks for the fastest time (4 hours), while the reference computes the difference between routes (1 hour).
- Coverage: 1,486/2,096 VN IDs; ViGSM8K 960/1,000; ViMathQA 330/900; VNHSGE 196/196. Remaining: 610.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/115810-615261-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/115810-615261-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/115810-615261-vn-review-batch/review-summary.json)
- [Finding: question/reference target mismatch](../../../data/processed/audits/2026-12-01/115810-615261-vn-review-batch/finding-5410.json)

## Limits

- This is coordinator-assistant review, not human or independent statistical review. No model inference, pilot, or label generation was run.
