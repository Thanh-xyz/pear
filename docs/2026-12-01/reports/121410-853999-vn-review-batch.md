# 121410-853999-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 20 previously uncovered IDs: 10 ViGSM8K + 10 ViMathQA.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/121410-853999-vn-review-batch/blind.jsonl), SHA256 `e557e4bcb607a431efb3a1a91ffb5be2f889e39ce55a98b016d86db137c91548`.
- Reference comparison: 18/20 matches; 2 reference-label findings. `vimathqa-vimathqa_train_v1-275` labels 6/10 as B although it is A; `vimathqa-vimathqa_train_v1-2778` labels x=90 as B although it is A.
- Coverage: 1,546/2,096 VN IDs (vigsm8k 990, vimathqa 360, vnhsge 196). Remaining: 550.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/121410-853999-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/121410-853999-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/121410-853999-vn-review-batch/review-summary.json)
- [Finding 275](../../../data/processed/audits/2026-12-01/121410-853999-vn-review-batch/finding-1.json)
- [Finding 2778](../../../data/processed/audits/2026-12-01/121410-853999-vn-review-batch/finding-2.json)

## Limits

- This is coordinator-assistant review, not human or independent statistical review. No model inference, pilot, or label generation was run.
