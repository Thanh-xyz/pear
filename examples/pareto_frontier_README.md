# Offline Pareto frontier (AP224, synthetic checks only)

This utility closes only the testable **offline frontier calculation** part of
Pareto v2 in [week04.md:55](../docs/templates/weeks/week04.md#L55). It does **not**
complete the validation R1–R7 table required by
[week04.md:50](../docs/templates/weeks/week04.md#L50), certify full router coverage,
compute APGR/CPT, select a production router/threshold, or run any model calls.

```python
from eval.pareto_frontier import mark_pareto_frontier

# comparison comes from assemble_router_comparison(...); see the comparison guide.
annotated = mark_pareto_frontier(comparison["table"])
print(annotated[["point_id", "pareto_status", "dominance_witnesses",
                 "pareto_unavailable_reason"]])
```

Input is a nonempty normalized pandas DataFrame with explicit `router_alias`,
`threshold`, `split`, `scope_rows`, `ordered_scope_ids_sha256`, and known
`cost_basis` on every row. It reuses the existing assembler validation without
changing its contract. All points, including unavailable ones, must declare the
same split, ordered scope and cost basis. Scope hashes remain declarations, not
proof of data provenance. Missing/unknown cost basis is rejected conservatively.

The returned copy retains input rows, index, router aliases, thresholds and
metrics unchanged. A point ID is the tuple `(router_alias, threshold)`; duplicate
IDs are rejected. The four annotation columns must not already exist. Thresholds
follow the existing [0,1] contract. Invalid/nonfinite numeric values are rejected;
null/NaN objective metrics mean unavailable, never zero. Zero cost is valid.

Only full `accuracy` (maximize) and `cost_usd` (minimize) are compared. Neither
`accuracy_observed`, billed cost, nor known-cost subtotals can substitute. Existing
coverage counts, when present, must support strict metrics. Missing objectives
are retained as `unavailable` with a reason and no witnesses. Available points
are `dominated` iff another available point has no worse accuracy and cost, and
is strictly better on at least one. Equal coordinates never dominate each other.
Every dominated point carries **all** directly checkable dominating point IDs,
sorted deterministically; no tolerances, interpolation or hidden tie breaking.
`frontier` means nondominated among supplied available points only, not globally
optimal or certified with respect to missing routers. Input order is preserved;
annotations keyed by point ID are invariant under row permutation.

Runtime and worst-case witness storage are O(n²), appropriate for operating-point
tables, not raw predictions. No writes, aggregation, selection, or API calls are
performed. Independent synthetic exhaustive-oracle tests run with:

```sh
.venv/bin/python -m pytest tests/test_pareto_frontier.py tests/test_router_comparison.py
```
