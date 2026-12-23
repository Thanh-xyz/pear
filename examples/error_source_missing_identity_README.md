# AP383 — source identity in offline error analysis

This completes offline week07:13–20 analysis, not labeling or dataset correction.
`summarize_route_errors` and `analyze_non_monotonicity` now group by a tagged
`(source_is_missing, source)` identity. All scalar missing values share a bucket;
the literal source name `<missing>` is a separate bucket. Inputs are not changed.

`by_source` retains `<missing>` as the missing bucket's display value for backwards
compatibility, but adds `source_is_missing` even on empty tables. Consumers must
use both columns as the identity, not `source` alone. Week 7 exports both columns
without changes to its CSV writer. Plots quote literal source names and leave
the missing marker unquoted. The balanced sampler's existing `source_missing`
column and packet behavior are unchanged.

Run synthetic checks:

```sh
.venv/bin/python -m pytest tests/test_error_source_missing_identity.py tests/test_error_review_sampling.py tests/test_run_week7_analysis.py -q
```

The Week 7 regression injects missing scalars at the normalized-frame boundary
to test analysis and export, not upstream source ingestion. Existing ingestion
in `scripts/run_heldout_eval.py` can coerce absent source to an empty string;
that separate upstream normalization is outside this change. Historical outputs
are not rewritten. No model API, gold, split, review packet or source data is changed.
