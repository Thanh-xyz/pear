# AP313 — Sensitivity to rating attrition (offline)

Run from repository root:

```bash
.venv/bin/python -m examples.tutor_rating_attrition_offline
.venv/bin/python -m pytest tests/test_tutor_rating_attrition_offline.py -q
```

Supports the limitations discussion in [week05 lines 50–51](../docs/templates/weeks/week05.md#ngày-4-t5-2412-đánh-giá-tutor-định-tính): rubric Đúng / Rõ ràng / Sư phạm / Tiếng Việt tự nhiên and self-rating versus LLM-judge agreement. **No actual human review or judge inference has occurred; real-review acceptance remains open.** No evaluator implementation is changed.

The deterministic packet contains 8 identities (4 string IDs × hint/full), each with a sealed payload hash and four rubric criteria. The entire reference/judge schedule and prespecified policy are hashed before either mask is applied. Both sides retain `reviewer_kind=fixture`; packet items remain `not_reviewed`. A digest detects accidental changes, not authenticity.

Reference scores by ID are `[1,2,1,5]`, judge scores `[1,2,5,1]`, repeated over modes and criteria. One mask removes judge cells for IDs 003/004 (high disagreement); the other removes 001/002 (low disagreement). Both remove 16 of 32 judge cells: 50% judge attrition, or 25% of all 64 individual rating cells. Reference scores are never removed. Observed scores never change. This is deliberate outcome-dependent selection, not a random-missingness simulation or a fitted missingness model.

Full exact agreement is 0.5 and MAE is 2 across 32 cell pairs. At identical 0.5 coverage, complete-case exact agreement is 1 / MAE 0 when high disagreements disappear, versus 0 / MAE 4 when low disagreements disappear. Tables report expected and observed pair counts and side-specific coverage counts for all/mode/criterion combinations. A pair here means one identity × criterion, not one independent review; repeated criteria are not independent evidence.

Missingness is represented by deleted score keys or absent rows, never score 0 or an imputed value. Descriptive output uses null for missing cells and undefined correlations (including empty and constant cases). Joins use config/id/mode/payload_hash, never list position; duplicate, stale-hash and changed-score returns fail validation.

`descriptive_analysis` is a separate synthetic **cellwise complete-case** calculation, not a partial-packet call to `compute_packet_agreement`. The official wrapper still requires every identity and all four scores. Tests assert API roles only on copies to reach its completeness checks; those copies do not establish human authorship. Reported `official_packet_agreement` remains null. Socket creation, connections and DNS are denied during the example. Usage/cost remain unknown/null; no model calls occur.

This witness shows that equal missingness rates do not guarantee comparable complete-case agreement, even on the exact same packet and locked full scores. It does not estimate real attrition, recover missing ratings, establish Tutor quality, resolve same-family judge bias, or replace held-out/human review. Before real interpretation, collect and document actual coverage and missingness reasons by mode/criterion and preserve the complete-packet evaluator contract.
