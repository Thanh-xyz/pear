# DATA-REGISTRY-V2 full prepare baseline check

- Run: 141722-344166-data-registry-v2-prepare-check · Date: 2026-12-02 (Asia/Ho_Chi_Minh)
- Task/week: DATA-REGISTRY-V2 / week 01
- Status: PARTIAL

## Result

The full prepare_dataset pass completes from the pinned raw snapshots, accepted translations, and the exact corrections file used by V1. It preserves content hashes across all 24,753 staging IDs and reports 2,996 selected rows, group leakage 0, and common split changes 438.

The post-prepare comparison has 7 status differences: those rows are quarantined by the fresh grouped build but eligible in V1. The selected ID sets differ by 15 IDs in each direction, and 438 common selected rows receive a different split. Group leakage is 0. These are explicit deltas from a fresh full regroup, deduplication, selection, and split; the project plan calls for this pass and says not to assume unchanged splits. The seven quarantine reasons still need inspection before release. V1 remains unchanged.

## Decision

Use the full raw rebuild as the intended V2 path, with its ID and split changes reported against V1. Next inspect the seven newly quarantined rows, compose the 171 proposals with traced supersession, preview the revised selected set, review replacement candidates before final selection, and run the grouped build again. Keep the replacement review gate; do not preserve V1 splits as an unstated constraint.

No registry was written, no V2 was exported, and no inference/labels/API/Git history writes occurred. Human/independent reviewers 0/0; usage/cost null.

- Evidence: full-prepare-comparison.json and dataset-id-delta.json
