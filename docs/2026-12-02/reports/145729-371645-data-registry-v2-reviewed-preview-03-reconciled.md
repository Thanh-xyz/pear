# DATA-REGISTRY-V2 pending candidate reconciliation

- Run: 145729-371645-data-registry-v2-reviewed-preview-03-reconciled · Date: 2026-12-02 (Asia/Ho_Chi_Minh)
- Task/week: DATA-REGISTRY-V2 / week 01
- Status: PARTIAL

## Correction

The prior preview counted 45 replacement candidates as pending, including vimathqa-vimathqa_test_v1-825. Its V1 trace has the exact source revision and post-review content hash of the candidate, so this is a completed prior review and should not be assigned again. The corrected current list has 44 pending rows: 21 ViGSM8K and 23 ViMathQA.

No source data, correction decisions, split, or V1 artifact changed. The preview still contains 2,995 selected rows and group leakage 0. The exact trace comparison is in prior-review-reconciliation.json.

## Next work

Review the 44 actual pending IDs from replacement-candidates-current.jsonl, recomputing selection after fixes or quarantine. No V2 was exported; human and independent review remain 0.

- Evidence: reconciliation-summary.json, prior-review-reconciliation.json
