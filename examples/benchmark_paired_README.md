# Offline paired benchmark uncertainty (AP060)

Run `.venv/bin/python examples/benchmark_paired_offline.py --output-dir /tmp/opencode/paired-demo`.
The two JSON outputs contain a comparison and an ID/group manifest. These are
**synthetic only**, not real benchmark results or acceptance evidence.

`eval.benchmark_paired.compare_paired_benchmarks(left, right)` accepts record
sequences or pandas DataFrames. Required columns: nonempty string `id`, `group`.
Optional `correct` is strictly boolean; `cost_usd` is finite nonnegative numeric.
Omitted values, None, pandas NA and numeric NaN are unknown. Malformed values
(including textual `unknown`) are rejected, not silently coerced. Error/empty
answer rows are ungraded but can retain known spend. Numeric IDs are rejected
rather than coerced (preserve leading zeros at ingestion).

Both deltas are **right minus left**. Accuracy uses fractions, cost uses **mean
USD per ID**, not total spend. Estimands are ID-weighted complete-case means,
separately for each metric. Reports include counts, unmatched IDs, eligible IDs,
known counts per side and coverage against paired IDs and the union of IDs.
No inference is made about missing outcomes or missing costs.

The seeded 95% percentile cluster bootstrap draws G eligible groups with
replacement G times, preserving all metric-complete ID pairs in each draw.
Unequal group sizes retain their ID weights (ratio of sums per replicate).
Canonical ID/group sorting makes results invariant to record order. Groups are
externally supplied independent units: this tool cannot verify independence.
No eligible observations yields null estimates/CI; a single group gives a
degenerate CI that should not be interpreted as population certainty. Few groups
and missing-not-at-random observations limit interpretation. No live runner,
existing CI, thresholds or reports are changed.
