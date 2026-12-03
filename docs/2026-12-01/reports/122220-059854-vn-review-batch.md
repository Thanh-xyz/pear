# 122220-059854-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 20 previously uncovered IDs: 10 ViGSM8K + 10 ViMathQA.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/122220-059854-vn-review-batch/blind.jsonl), SHA256 `a4449349a3b2e1fc6d7050c7c1dac54bea9a5e0eaddc1c68755bd4210146caaa`.
- Blind reference comparison: 18/20 exact matches; 1 formatting-equivalent match (`36000` vs `36,000`) and 1 reference-scope finding. `vigsm8k-train-914` asks to release half of all birds, but the reference releases half of gray birds only.
- Coverage: 1,566/2,096 VN IDs (vigsm8k 1000, vimathqa 370, vnhsge 196). Remaining: 530.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/122220-059854-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/122220-059854-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/122220-059854-vn-review-batch/review-summary.json)
- [Finding: scope mismatch](../../../data/processed/audits/2026-12-01/122220-059854-vn-review-batch/finding-914.json)

## Limits

- This is coordinator-assistant review, not human or independent statistical review. No model inference, pilot, or label generation was run.
