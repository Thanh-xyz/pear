# Threshold grid completeness — synthetic/offline only

Run from repository root:

```sh
.venv/bin/python -m examples.threshold_grid_completeness_offline
.venv/bin/python -m pytest tests/test_threshold_grid_completeness_offline.py tests/test_threshold_sweep_units.py -q
```

The hand-authored four-row fixture locks string IDs, independent tier scores,
correctness and synthetic selected-tier costs before either grid is evaluated.
No files, real val/test labels, fitting, model/network calls, prices or deployment
configuration are read. `split=val` is only the simulator's synthetic schema tag.
Latency is unknown and overhead measurement is disabled; neither is reported as zero.

The harness calls the existing simulator, inherited production `Router.route`,
and both existing constrained selectors. It never substitutes a new selector.
The sparse grid is `[0, .5, 1]`. The reference grid includes 0/1, all unique
scores and each legal next representable float above a score. For `>=`, equality
is still eligible; just above it may change dispatch. Above 1 is not legal.
Between consecutive scores all comparisons are constant. Thus these candidates
cover all dispatches reachable by one shared threshold on this fixed fixture.
This is **not** a claim about all conceivable routers or arbitrary per-ID routing.

An independent oracle enumerates all 81 tier vectors and intersects exact rational
interval constraints, not another threshold grid. It finds five reachable policies
versus three on the sparse grid. Dispatch vectors are ordered by sorted string ID.
The missing `(1,0,1,0)` policy has accuracy 1 and modeled cost .002 USD/query;
the sparse budget winner `(2,0,1,0)` has accuracy .75 at .00275 USD/query.
Under a 3 USD/1000-query budget the reference is strictly better. At target
accuracy .95 the sparse set is infeasible while the reference is feasible.
The .95 target here is an absolute synthetic constraint, **not** a measured B2
baseline or the production 95%-of-B2 requirement.

Tests check all oracle policy metrics, both objective optima, redundant thresholds,
row permutation, exact ties, nonmonotone scores, endpoints, fallback Pro, and
genuinely infeasible constraints. Output includes the fixture SHA-256, full policy
vectors and a pandas-generated comparison table with feasibility, policy counts,
accuracy and cost units. Unknown billed costs remain unclaimed.

This supplies only the offline methodological subcriterion of week04:48:
**optimal-on-grid differs from optimal-over-attainable-policies**. It does not
complete or tick the real validation result table at week04:50, choose an official
threshold, establish generalization, or change selector/threshold behavior.
