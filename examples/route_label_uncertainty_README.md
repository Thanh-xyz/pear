# Routing label-set sensitivity (AP334, offline)

Run `.venv/bin/python -m examples.route_label_uncertainty_offline` from the
repository root. No file inputs, model calls, credentials or dataset reads.
The example is entirely synthetic and remains `not_reviewed`.

`eval.route_label_uncertainty.routing_label_bounds(rows)` accepts a pandas
DataFrame or sequence of mappings, each containing a unique nonempty string
`id`, numeric `predicted_tier` in 0–2 and a nonempty `acceptable_labels`
list/tuple/set in 0–3. Numeric codes follow the existing error-analysis module;
booleans and string codes are rejected. Missing fields, nulls and invalid
codes raise ValueError, never become label 3. Repeated labels are deduplicated.
Label 3 retains the existing separate `unsolvable_label3` category.

For an additive statistic, sum its per-ID minimum/maximum over acceptable
labels. These are **sharp marginal bounds**, since each independent ID may
choose a label attaining its own endpoint. Runtime is linear in rows times
the fixed number of labels/statistics; enumeration is only a test oracle.
The assumption is a Cartesian product of per-ID sets, not coupled review
constraints. No new gold is chosen, applied or written.

Output separates route counts, denominators, all-valid-pair rate bounds,
solvable-denominator bounds, each of the 12 confusion-cell bounds and per-ID
certain/possible routes. Label 3 contributes to the fixed all-valid denominator.
Empty input has zero counts and null rates. Conditional-solvable rates are not
reported: numerator and denominator bounds alone cannot generally be divided.
`under_minus_over_count_bounds` directly bounds the signed count contrast;
it is not obtained by assuming marginal endpoints are jointly attainable.

**Confusion-cell bounds need not be achieved simultaneously.** They are a
list of cell intervals, not two confusion matrices representing actual gold
configurations. Route-count endpoints likewise describe separate extrema.
For one prediction with labels {0, 2}, the two relevant cell maxima are both
one but no single assignment can have both cells equal to one.

The synthetic combined example has three valid IDs: under-route [1,2],
over-route [0,1], exact [0,1], label-3 [0,1]; the all-valid denominator is 3,
while the solvable denominator ranges from 2 to 3. The first ID is certainly
under-routed even though its label is unresolved. The second flips from
over-route (label 0) to under-route (label 2), with signed contrast [-1,1].

This closes only the offline sensitivity-tool portion of week07:13–19.
It does not replace manual review of 30/20 cases, resolve unknown val/test,
apply adjudicate-v1, evaluate held-out data or change thresholds/splits/gold.

Validation:
`.venv/bin/python -m pytest tests/test_route_label_uncertainty_offline.py tests/test_route_label3_denominators_offline.py -q`
