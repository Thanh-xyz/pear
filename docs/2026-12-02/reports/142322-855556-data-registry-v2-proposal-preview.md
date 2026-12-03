# DATA-REGISTRY-V2 proposal and replacement preview

- Run: 142322-855556-data-registry-v2-proposal-preview · Date: 2026-12-02 (Asia/Ho_Chi_Minh)
- Task/week: DATA-REGISTRY-V2 / week 01
- Status: PARTIAL — preview only

## Composition

All 171 proposal hashes match the fresh baseline corrected rows. The effective correction view contains 1,333 unique IDs, with 170 proposal actions applied as corrections. Five prior review records were superseded by the newer decisions. For vigsm8k-train-4128, the prior explanation fix is preserved and the new review disposition is kept in the 171-row adjudication/supersession trace; no duplicate correction ID is appended.

Ordinary fixes do not release quarantined rows. No proposed action used the supported structural MCQ revalidation path. Full action and before/after lineage are in effective-corrections.jsonl and supersession-trace-171.jsonl.

## Preview

The grouped preview selects 2,995 rows, with 101 newly selected IDs outside V1 and the 171 proposal set. All replacement candidates are held for review before final selection. Their source, content hash, question, gold, explanation, choice and split details are in replacement-candidates.jsonl. The complete status delta and conflict reasons are in status-delta-v1.jsonl.

This preview is not a published V2 or final selection. V1 is unchanged. Human/independent reviewers are 0/0; no API, inference, labels, or Git history writes occurred; usage/cost are null.

## Next work

Review every replacement candidate against its pinned source and gold, quarantine unresolved cases, then rerun full regroup/dedup/split and verify quotas, group leakage, source/split counts, hashes, and the seven status differences. Export a separate V2 only after the replacement review passes.

- Evidence: proposal-preview-summary.json
