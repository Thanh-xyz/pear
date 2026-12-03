# 114512-515181-vn-review-batch

## DATA-02-IR checkpoint

- Reviewed 20 previously uncovered IDs: 10 ViGSM8K + 10 ViMathQA.
- Questions-only ledger sealed before reference access: /home/thanh/Documents/1.Projects/Nlp-project/data/processed/audits/2026-12-01/114512-515181-vn-review-batch/blind.jsonl (SHA256 `09f640f397a8966dade3cdf66cc57473b85f60cdc0eb5ce23e0635ef02d6d057`).
- Reference comparison: 19/20 matches; 1 mismatch. The mismatch is a reference-unit finding for `vigsm8k-train-3302`: the question asks for 200 pairs, while the reference reports 400 individual plugs.
- Coverage: 1,466/2,096 VN IDs; ViGSM8K 950/1,000; ViMathQA 320/900; VNHSGE 196/196. Remaining: 630.
- No V1, registry, or prior 81 dispositions changed.

## Evidence

- [Blind ledger](../../../data/processed/audits/2026-12-01/114512-515181-vn-review-batch/blind.jsonl)
- [Review ledger](../../../data/processed/audits/2026-12-01/114512-515181-vn-review-batch/reviews.jsonl)
- [Coverage index](../../../data/processed/audits/2026-12-01/114512-515181-vn-review-batch/coverage-index.jsonl)
- [Summary](../../../data/processed/audits/2026-12-01/114512-515181-vn-review-batch/review-summary.json)
- [Finding: unit mismatch](../../../data/processed/audits/2026-12-01/114512-515181-vn-review-batch/finding-3302.json)

## Limits

- This is coordinator-assistant review, not human or independent statistical review. No model inference, pilot, or label generation was run.
