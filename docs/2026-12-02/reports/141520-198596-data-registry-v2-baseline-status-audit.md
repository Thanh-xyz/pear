# DATA-REGISTRY-V2 baseline status comparison

- Run: 141520-198596-data-registry-v2-baseline-status-audit · Date: 2026-12-02 (Asia/Ho_Chi_Minh)
- Task/week: DATA-REGISTRY-V2 / week 01
- Status: PARTIAL

## Result

Fresh normalization produced 24,753 rows, applied 902 accepted translation records, and used the pinned 1,168-row correction input. Content hashes match V1 for all 24,753 rows, and all 171 proposal hashes match the fresh corrected stage.

The comparison before prepare_dataset found 212 status differences: 24,541 of 24,753 statuses match. V1 staging is post-group/dedup, while the fresh comparison at this point is correction output before those steps. The cause of the remaining difference is unresolved; status-comparison.json records both distributions and this limitation. I will check after the full prepare_dataset pass before building a separate version.

No registry or V2 was written. V1 remains unchanged. No inference, labels, API calls, or Git history writes occurred; reviewers 0/0, usage/cost null.

- Evidence: status-comparison.json
