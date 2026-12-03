# DATA-REGISTRY-V2 — review evidence correction

- Task/week: DATA-REGISTRY-V2 / 01
- Run: 150113-777870-data-registry-v2-review-evidence-correction; date 2026-12-02 (Asia/Ho_Chi_Minh)
- Status: PARTIAL

One review record was mispaired: vigsm8k-train-825 is the bed-and-frame purchase question, but its prior reason/evidence described a cat-food question. Its pinned source revision and content hash were verified. The corrected calculation is (75 + 10 × 75) × 0.8 = 660. Action remains review; no question, gold, explanation, status or split changes.

The original decision is preserved in evidence-correction-trace.json. Continue from effective-corrections-after-review-59-corrected.jsonl in this audit directory. Do not use the older effective registry without this correction. The pending list remains 44 unique IDs (21 ViGSM8K, 23 ViMathQA); JSON records written here use null rather than nonfinite NaN.

Grouping was not rerun because this changes review evidence only. Prior preview remains 2,995 selected rows, group leakage 0; these are reused measurements, not a new build. V1 dataset and manifest hashes are recorded in summary.json and remain unchanged.

No V2 export, model/API calls, labels, independent/human certification, commit or push occurred.

Evidence: summary.json and evidence-correction-trace.json.
