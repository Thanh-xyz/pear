# DATA-REGISTRY-V2 replacement review batch 03

- Run: 144923-812447-data-registry-v2-replacement-review-03 · Date: 2026-12-02 (Asia/Ho_Chi_Minh)
- Task/week: DATA-REGISTRY-V2 / week 01
- Status: PARTIAL

## Result

Checked 20 rows from the current candidate list. Added 19 new decisions: 16 unchanged reviews, two hash-bound fixes, and one quarantine. The remaining candidate is an existing V1 review trace; its source revision and post-review content hash exactly match, so the prior decision is reused without a duplicate correction ID.

The quarantine is the square-lake question whose travel times imply sides of 20 and 5 miles. One ViMathQA gold correction changes C to D because 9 cm is option D, with the explanation label corrected. Another explanation typo is fixed from 105,39 to 105,309 while gold B remains unchanged. Row-level decisions are in replacement-decisions-19.jsonl; reused trace evidence is in prior-review-evidence.json.

The initial file-generation attempt stopped at a count assertion before writing decisions; the corrected batch now covers all 20 candidate rows.

## Limits

Review was coordinator-led; human and independent reviewers remain 0. This is not dataset-wide semantic certification. Candidate selection must be recomputed after fixes and quarantine. No V2 export, inference, labels, API calls, or Git history writes occurred; usage/cost are null.
