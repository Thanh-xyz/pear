# 145114-085170-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 10 previously uncovered ViMathQA IDs, questions-first.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/145114-085170-vn-review-batch/blind.jsonl), SHA256 `04cd6535d041784ff648ef88d9b7b081609dcd5505f4b45286af64410be9cdc4`.
- Reference comparison: 9/10 exact label matches; 1 reference conversion error. For `vimathqa-vimathqa_train_v1-939`, 7 m 4 cm is 704 cm (B), while the reference converts 7 m as 70 cm and selects D=74.
- Finding: one reference unit-conversion error, recorded by source ID/hash; no source correction or gold change was applied.
- Coverage: 2,096/2,096 VN IDs (ViGSM8K 1000, ViMathQA 900, VNHSGE 196). Remaining: 0.
- No V1, registry, or prior 81 dispositions changed.
- Cumulative continuation from ViMathQA coverage440 to900:460 unique IDs;447 exact reference-label matches,7 reference discrepancies,6 unresolved questions,19 finding records,11 post-reference assistant corrections. See [completion summary](../../../data/processed/audits/2026-12-01/145114-085170-vn-review-batch/vimathqa-completion-summary.json).

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/145114-085170-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/145114-085170-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/145114-085170-vn-review-batch/review-summary.json)
- [Finding ledger](../../../data/processed/audits/2026-12-01/145114-085170-vn-review-batch/findings.jsonl)

## Limits

- Coordinator-assistant review only; not human or independent statistical review. No model inference, pilot, or label generation was run.
