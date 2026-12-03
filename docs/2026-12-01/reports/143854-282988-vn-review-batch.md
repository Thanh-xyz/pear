# 143854-282988-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 50 previously uncovered ViMathQA IDs, questions-first.
- Questions-only ledger sealed before reference access: [blind ledger](../../../data/processed/audits/2026-12-01/143854-282988-vn-review-batch/blind.jsonl), SHA256 `bf6cf86d680597433019a40add68f7bc7219d910177f8c203c0b83ef63bc8085`.
- Blind answers initially: 46/50 exact label matches and 4 discrepancies. Two assistant option-letter errors were corrected with ID/hash traces; final ledger has48/50 exact label matches and2 source-level label/choice findings.
- Findings: 2 source-level issues. `vimathqa-vimathqa_test_v1-293` has two equivalent correct choices (C and D). `vimathqa-vimathqa_train_v1-1438` has a reference label/text conflict: the explanation says the claim is false (choice B), then marks “A. Sai” while choice A says Đúng. No source corrections were applied.
- Coverage: 1,986/2,096 VN IDs (ViGSM8K 1000, ViMathQA 790, VNHSGE 196). Remaining: 110.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Review ledger](../../../data/processed/audits/2026-12-01/143854-282988-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/143854-282988-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/143854-282988-vn-review-batch/review-summary.json)
- [Finding ledger](../../../data/processed/audits/2026-12-01/143854-282988-vn-review-batch/findings.jsonl)
- [Correction trace](../../../data/processed/audits/2026-12-01/143854-282988-vn-review-batch/correction-trace.jsonl)

## Limits

- Coordinator-assistant review only; not human or independent statistical review. No model inference, pilot, or label generation was run.
