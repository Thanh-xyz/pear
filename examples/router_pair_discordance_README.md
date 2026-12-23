# Locked router pair — offline diagnostic

Run from repository root:

```sh
.venv/bin/python -m examples.router_pair_discordance_offline
.venv/bin/python -m pytest tests/test_router_pair_discordance.py tests/test_router_comparison.py
```

The example calls `eval.router_pair_discordance.analyze_router_pair` directly.
Its seven synthetic IDs and all outcomes/labels are hashed using SHA-256 over
sorted-key compact JSON. The printed packet includes that hash and provenance.
No data download, model/API invocation, training or threshold choice occurs.

## Input contract

Pass two pandas DataFrames or record tables, each containing `id` (nonempty
string, leading zeros preserved) and `correct` (boolean or null only). Missing
correctness is a retained row with null, not an absent ID. Numeric correctness,
including 0/1/3, is rejected. Routing `label=3` in another column is independent
of correctness; no label or model error is converted into False.

Supply `metadata_a` and `metadata_b`, each containing distinct `alias`, opaque
nonempty `operating_point` locked-point identifier, `split` (train/val/test),
and a nonempty JSON `provenance` mapping. Callers should include dataset revision,
input hash, frozen router configuration and correctness definition there. These
are declarations, not attestation of the files or of an actual threshold lock.
Optional row metadata columns must match. Different splits, duplicate IDs,
non-string IDs and unequal ID scopes fail closed. No positional join occurs;
both tables must explicitly retain every ID in the declared scope.

## Output and denominators

`cells` always has both_correct, only_a_correct, only_b_correct, both_wrong and
missing_observation. The first four partition complete pairs. Counts, IDs and
rates are provided, with rates using **all scope IDs**, not complete pairs.
`summary` reports complete coverage, missing A/B/both/either, and complete-pair
accuracy for both routers. Delta is `(only A - only B) / complete_pairs`, null
when no complete pair exists. Full-scope delta stays null when coverage is
partial. `pairs` and `ids_by_cell` give sorted IDs for manual review; records
start `not_reviewed` and are not evidence that a human has reviewed errors.
Empty scopes are supported with null rates, not zero accuracy.

The fixture has four complete pairs, one in each cell, and three incomplete
pairs. Both complete-pair accuracies are 1/2 with delta zero, yet their errors
differ on IDs 002 and 003. Missing counts are A=2, B=2, both=1, either=3.

## Scope of evidence

This packet supplements **week04:50** router comparison with per-ID descriptive
evidence that aggregate accuracy hides. It supplements **week07:13–20** error
review with explicit discordance/error/missing ID lists. It does not replace a
routing confusion matrix or infer under/over-routing from correctness. It does
not change `assemble_router_comparison`, compute new p-values, choose a router
or threshold, or close acceptance of real validation/test evaluation. Real
data, independent review and primary-router selection remain pending.
