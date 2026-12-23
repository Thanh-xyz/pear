# Opt-in source-balanced routing error review preparation

`eval.error_analysis.sample_error_cases_by_source(rows, n_under=30, n_over=20,
seed=42)` returns `samples`, a pandas `by_source` table, and an `overall` table.
It does not change `sample_error_cases`, existing packet builders, or locked
AP034/AP100 packets. Use a new output destination; never overwrite a sealed
packet. This helper returns candidate records, not a sealed review packet.

## Quota algorithm

Sources follow first appearance in the input. Each error type is allocated
independently. The reported per-source `target` is an equal integer split of
the requested total over **all observed sources**, including sources with no
eligible errors of that type; earlier sources receive the remainder. Actual
allocation is capped round-robin: give each non-exhausted source one slot per
pass, skipping exhausted pools until `min(requested, eligible pool)` is filled.
This redistributes unavailable quota, so `selected` may exceed a source's
nominal `target`. Every eligible source is covered when the budget permits;
if it does not, earlier eligible sources get priority. This is a documented
design choice, not random selection of source quotas. Within each source,
NumPy's seeded generator draws without replacement. Reproducibility requires
the same input order, seed, column mapping, and NumPy behavior.

`by_source` contains `route`, `source`, `source_missing`, `target`, `available`,
and `selected`. Missing/None/NaN/pandas-NA sources share a bucket; the explicit
`source_missing` flag distinguishes it from literal names such as `<missing>`
or an empty string. Source values must be strings or missing. IDs must be
unique nonempty strings across all input rows; duplicates are rejected rather
than silently deduplicated. No group/content deduplication is implied.
`overall` reports target/available/selected/shortfall for both error types,
even for an empty input, so shortages against 30/20 are visible.

Only valid numeric routing pairs enter pools, using the existing classifier;
unknown/invalid codes, exact routes and label 3 are excluded. Optional
`pred_col`, `label_col`, `source_col` map custom fields. Quotas and seed must
be nonnegative integers (not booleans). All returned candidate records are
copies with `review_status="not_reviewed"`; input records are not modified.
As with the legacy sampler, copies are shallow: do not mutate nested evidence.

## Interpretation and safety

This is an **opt-in sample-design tool**, not the default statistically
representative sample and not an estimate of population error rates. Small
sources are deliberately overrepresented. Source-balanced selection is not
correctness adjudication, human review, or completion of week07:18–19's
30 under-route / 20 over-route manual reviews. Do not tick those checklist
items or change review statuses merely because candidates were selected.
Tests use synthetic rows only; no held-out data or live API is needed.
