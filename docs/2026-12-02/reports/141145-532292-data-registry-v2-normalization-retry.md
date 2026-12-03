# DATA-REGISTRY-V2 fresh normalization checkpoint

- Run: 141145-532292-data-registry-v2-normalization-retry · Date: 2026-12-02 (Asia/Ho_Chi_Minh)
- Task/week: DATA-REGISTRY-V2 / week 01
- Status: PARTIAL
- Input: pinned V1 manifest and source snapshots

## Result

The correction input is now correctly pinned: configs/data_corrections.jsonl has 1,168 rows and its SHA matches the V1 manifest. Fresh raw normalization and all three translation bundles completed. The full baseline correction pass and exact comparison to V1 are recorded in baseline-reconciliation.json, along with source counts and protected V1 hashes.

The 171 proposals were checked against the freshly corrected stage. This checkpoint is a reproducibility gate; it does not yet apply the 171 decisions, review replacement questions, build V2, or certify semantic quality. V1 remains unchanged.

## Next work

Compose supersession records against the fresh normalized hashes, preserve the prior explanation fix for vigsm8k-train-4128 while retaining its new review disposition in a separate decision trace, keep quarantine unless explicit supported revalidation passes, then preview and review replacement candidates before the final grouped build.

No inference, pilot, labels, API calls, or Git history writes were performed. Human/independent reviewers: 0/0; usage/cost: null.

- Evidence: baseline-reconciliation.json
