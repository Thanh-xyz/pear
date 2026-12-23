# Offline Verify diagnostics (AP066)

Run from the repository root on **existing graded** chain JSONL:

```bash
.venv/bin/python -m eval.verify_diagnostics path/to/graded-chain.jsonl
```

No model, judge, credentials, or gold/label modification is involved. Input uses
the public `eval.chain_eval` loader and summary validation: strict boolean/null
grades and verdicts, outcome/error gating, unique split/id/config/mode identity,
and strict JSON. Malformed records/JSON fail rather than becoming wrong answers.
This module does not reparse raw Verify responses or grade individual rounds.

Output `rows` is stratified by split, config and mode; missing mode stays JSON
`null`, separate from `full` and `hint`. Each group includes its own scope and
limitation. The 2×2 contains only non-error rows with two boolean values:

| Logged verdict | final correct=true | final correct=false |
|---|---|---|
| true | accepted_correct | accepted_wrong |
| false | rejected_correct | rejected_wrong |

`accepted_but_wrong` reports accepted_wrong / (accepted_correct + accepted_wrong).
`rejected_but_correct` reports rejected_correct / (rejected_correct + rejected_wrong).
Each has explicit count, denominator and rate; zero denominator gives rate null.
These rates are conditional on comparable accepted/rejected rows, not all rows.

Coverage buckets are disjoint, with priority error first, then missing verdict:
`n_total = n_error + n_no_verify + n_unknown + n_comparable`.
`n_unknown` means boolean verdict but missing final correctness. Missing both
values counts as `n_no_verify`, not twice. Error rows cannot have a grade and
never enter the 2×2 even if a verdict survives. C0/C1 normally have no verdict;
they remain separate groups, not rejected answers. No rows means an empty table.

## Synthetic example only

Four C2 rows with `(verify_passed, correct)` = `(true,true)`, `(true,false)`,
`(false,true)`, `(false,false)` give one per cell and both mismatch rates 1/2.
Add an error, a missing verdict and a missing grade: total 7, comparable 4,
error 1, no_verify 1, unknown 1 (see `tests/test_verify_diagnostics.py`).

This diagnoses **association with final outcomes**, not mathematical logical
accuracy of individual verdicts. Verify is not ground truth. C2/C2-mix compare
the logged final Solve outcome, not intermediate attempts. For C3/C3-mix the
grade belongs to final Tutor output; it is **not a Solve grade** and a mismatch
cannot be attributed to Solve or Verify. Rejected C3 runs may be errors and
therefore excluded, producing selection effects. No cross-config causal claim
is warranted. The real 20-hard-question exercise still requires approved API
and independent labels; synthetic tests do not complete that exercise.
