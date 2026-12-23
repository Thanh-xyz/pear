# AP252 — offline paired correctness notebook

Open [notebook 80](../notebooks/80_router_pair_discordance_offline.ipynb) and Run All
with the repository virtual environment's Python kernel (repo root or `notebooks/`
working directory). No API, dataset load, threshold search or real test access.
The notebook imports AP240's `run_example` fixture and calls
`eval.router_pair_discordance.analyze_router_pair`; audit rules stay in that helper.

The saved deterministic fixture uses seed marker **252** (no sampling), seven
string IDs, four complete pairs and three IDs missing correctness. The five counts
are **1 / 1 / 1 / 1 / 3** in helper `CELLS` order. Coverage is **4/7**; complete-pair
delta A minus B is **0**, while full-scope delta is **null**, not zero. Both the
fixture SHA-256 and sorted scope-ID SHA-256 are displayed. Operating-point and
provenance fields are **caller declarations, not independently verified**.

Edit `SELECTED_GROUP` to `both_correct`, `only_a_correct`, `only_b_correct`,
`both_wrong`, `missing_observation`, or `None` for this entire synthetic fixture.
`filter_review(result, group)` returns a detached DataFrame in the helper ID-list
order, without reclassifying or recomputing the analysis. Unknown groups raise
`ValueError`. The default selected ID is `002`; all selections stay `not_reviewed`.
The table preview is capped at 20 rows. For an authorized future caller-supplied
scope, use the same helper contract: explicit boolean/null correctness, exact
matching string-ID sets, matching split and two prelocked metadata declarations.
Do not infer correctness from routing labels or silently treat unequal ID scope as
missing observations.

The chart displays ID counts (zero baseline), all five groups, and full-scope and
complete-pair denominators. This is **not** a tier × true-label confusion matrix,
superiority/significance evidence, a Pareto analysis, or the required manual review
of 30 under-route / 20 over-route cases. No actual human review is claimed.

Validation:

```sh
.venv/bin/python -m pytest tests/test_router_pair_discordance_notebook.py tests/test_router_pair_discordance.py
git diff --check
```

Tests execute a fresh kernel, inspect actual and saved outputs, spy on the shared
helper with in-process network denial, verify each filter's exact IDs and detached
state, test independent row permutations, nonzero A/B delta reversal and swapped
discordance groups, and reject mismatched scope/split.
