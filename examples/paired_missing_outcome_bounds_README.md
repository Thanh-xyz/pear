# AP196 — Missing correctness: worst-case paired accuracy bounds (offline)

Run from the repo root:

```sh
.venv/bin/python examples/paired_missing_outcome_bounds_offline.py
.venv/bin/python -m pytest tests/test_paired_missing_outcome_bounds_offline.py -q
```

`compare_missing_outcome_bounds(left, right, scope_ids=[...])` accepts two
synthetic benchmark-style lists of records or pandas DataFrames, one config per
input. Select a single split/mode/config upstream: ID must uniquely identify the
same question in both inputs. Scope is a required nonempty sequence of unique,
nonblank string IDs, not an inferred intersection or union. IDs are preserved
verbatim (`001` differs from `1`), never cast or stripped. Out-of-scope records
and duplicate IDs are rejected instead of silently dropped. No group weighting
or cluster sampling is performed: every target ID has weight 1/N.

Each row has `id` and optional `correct`: strictly Python bool or null (`None`,
`pd.NA`; an omitted field is unknown). Numbers, NaN and strings are rejected,
not coerced to bool. Optional `error` and `answer_text` must be string/null.
A nonempty error or explicitly blank/null response makes correctness unknown,
even with a stale bool flag. Omitted response metadata means this is already a
canonical outcome record, not evidence of a missing response. Nullable pandas
boolean columns are supported. No evaluator or production log is modified.

The output distinguishes `absent` (no row on that side) from `unknown` (row
exists but no usable correctness); counts and per-ID states retain that
distinction. Both states leave an unrestricted binary outcome for the bound.
IDs absent on **both** sides remain in the declared denominator.

## Estimands and interpretation

Direction is **right minus left** in accuracy fractions (multiply by 100 for
percentage points). `complete_pairs.delta` uses only IDs with both outcomes
known, and reports its denominator, IDs and coverage of the declared scope.
No complete pairs means delta null, denominator 0 and coverage 0, not accuracy 0.

For each side and ID let the feasible correctness range be `[y,y]` when known
and `[0,1]` otherwise. Sum `right_low - left_high` and
`right_high - left_low`, then divide both sums by the **full scope N**.
These endpoints are attainable when all unknown outcomes can vary freely;
any cross-config constraints or known equal predictions are deliberately not
assumed. All-known data collapse to the observed paired delta.

These are **worst-case descriptive partial-identification bounds for binary
correctness**, not a confidence interval, bootstrap, imputed true labels or an
unbiased population estimate. In particular, reversing configurations negates
and swaps the endpoints. No completed outcomes are returned or written to logs.

The 4-ID demo has 4 left rows, 2 right rows; 1 complete pair (25% coverage),
complete-case delta +1, full-scope bounds [-0.5, +0.25]. Left has 0 unknowns;
right has 1 present-unknown and 2 absent IDs. Thus a positive complete-case
comparison does not rule out a negative full-scope difference.

## Boundary with existing reporting

This closes only the synthetic/offline missingness-impact illustration for the
C0/C1/C2/C2-mix comparison table (week05), separate from complete-pair bootstrap
in `eval/benchmark_paired.py` and the week06 CI/reconciliation checks. Do not
label these endpoints `ci95` or mix them with bootstrap uncertainty. Existing
evaluators, bootstrap and simulation/execution reconciliation are unchanged.
No model calls, real val/test reads, gold changes, costs or latency estimates
are involved. It does not satisfy real accuracy or live benchmark acceptance.

Tests enumerate every filling of unknown binary outcomes on small fixtures,
including all 81 two-ID patterns, asymmetric absent/unknown rows, full-known
collapse, swap symmetry, invalid schema/scope, response failures, pandas input,
permutation invariance and input immutability.
