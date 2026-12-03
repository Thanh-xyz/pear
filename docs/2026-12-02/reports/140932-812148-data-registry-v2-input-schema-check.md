# DATA-REGISTRY-V2 input contract failure

- Run: 140932-812148-data-registry-v2-input-schema-check · Date: 2026-12-02 (Asia/Ho_Chi_Minh)
- Task/week: DATA-REGISTRY-V2 / week 01
- Status: FAIL before registry or dataset writes

## Finding

Fresh snapshot normalization and the three pinned translation bundles completed, then the reconciliation stopped when the V1 output file corrections.jsonl was passed to apply_corrections. That file is an applied trace with 12 fields; the function expects the nine-field input contract. The correct input source is configs/data_corrections.jsonl, which has 1,168 rows and the required nine fields.

No row counts were saved by the failed attempt. No registry or V2 was written, and V1 remains unchanged. The correction source has now been identified for a clean retry.

- **Evidence:** [failure.json](../../../data/processed/audits/2026-12-02/140932-812148-data-registry-v2-input-schema-check/failure.json)
