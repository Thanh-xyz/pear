# Fixed-scope missing-outcome notebook (AP275)

Open [the executed notebook](../notebooks/paired_missing_outcome_bounds_offline.ipynb).
It imports `compare_missing_outcome_bounds` and `synthetic_example` from
`examples/paired_missing_outcome_bounds_offline.py`; it does not copy the bounds
algorithm or change any audit, gold or routing rules.

## Reproduction

From the repository root, using the repository environment:

```bash
.venv/bin/python -m pytest tests/test_paired_missing_outcome_bounds_notebook.py tests/test_paired_missing_outcome_bounds_offline.py -q
git diff --check
```

The notebook test runs all cells in a fresh Python kernel, checks saved outputs,
and separately executes from `notebooks/` with network connections forbidden.
The notebook itself writes no logs or completions. Fixture and helper SHA-256
hashes are displayed; seed is not applicable because there are no random draws.
Synthetic records default to `not_reviewed` (not human-reviewed).

## Interpretation and limits

All three scenarios retain scope `['001', '2', '3', '4']`, preserving string IDs.
The coverage table separates absent, present-unknown and known by configuration;
`n_present` includes the latter two. Delta uses right-minus-left accuracy fraction.
Complete-pair delta divides by complete pairs, whereas full-scope bounds divide
by four IDs. Coverage always divides complete-pair count by the fixed scope size.

| Synthetic scenario | Pairs / scope | Complete-pair delta | Full-scope bounds |
|---|---:|---:|---:|
| asymmetric | 1 / 4 | +1 | [-0.5, +0.25] |
| no_complete | 0 / 4 | null | [-1, +1] |
| fully_observed | 4 / 4 | +0.75 | [+0.75, +0.75] |

These are descriptive worst-case bounds, **not CI or bootstrap**. No
missing-at-random assumption is used. Missing or failed responses are not wrong
answers and are not routing label 3; an undefined complete-pair delta remains
null rather than zero. No hypothetical completion is persisted into input logs.
The figure omits the null point and labels it explicitly.

This supplies only the offline missingness subsection supporting week05:44,
not the full C0/C1/C2/C2-mix accuracy/cost/latency table. Real metrics remain
unknown; no held-out logs, API calls, label collection or val/test decisions are
involved. The positive complete-case delta does not establish chain superiority.
