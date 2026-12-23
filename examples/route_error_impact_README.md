# Offline route-error impact (AP072)

`eval.route_error_impact.summarize_route_error_impact(rows)` accepts saved row
mappings or a pandas DataFrame. It returns `overall`, `by_source`, `by_label`,
and `by_source_label` (the last three are DataFrames). No API, file writes,
sampling, label changes, or manual-review decisions occur.

```python
from eval.route_error_impact import summarize_route_error_impact

rows = [
    {"id": "001", "source": "synthetic", "predicted_tier": 0, "label": 2,
     "correct_local": True, "correct_pro": False},
    {"id": "002", "source": "synthetic", "predicted_tier": 1, "label": 2,
     "correct_flash": False},
    {"id": "003", "source": "synthetic", "predicted_tier": 0, "label": 1},
]
summary = summarize_route_error_impact(rows)
assert summary["overall"]["under_route_correct"] == 1
```

## Synthetic interpretation only

| Case | Predicted / label | Selected correctness | Interpretation |
|---|---|---|---|
| 001 | 0 / 2 | local=True, Pro=False | under-route correct; confirmed observed non-monotonic pair |
| 002 | 1 / 2 | Flash=False | under-route observed wrong; escalation benefit unknown |
| 003 | 0 / 1 | missing | under-route unknown, not a failure |
| illustrative over-route | 2 / 0 | any/unknown | cost comparison, not automatically a wrong answer |

The executable three-row fixture has valid=3, excluded=0, under-route=3:
correct=1, wrong=1, unknown=1; correctness coverage=2/3. Correct under-routes
without an observed False at the label tier are **not** automatically called
confirmed non-monotonic. Correctness is accepted only as bool/numpy bool;
missing, failed/absent responses and other flag types remain unknown.

Routing uses the exact `error_analysis` convention: numeric predicted tiers
0–2 and labels 0–3. String labels (including `"2"`), booleans, invalid codes,
and missing pairs are excluded, without coercing or changing the source gold.
Label 3 is `unsolvable_label3`, not under-route. Missing source uses `<missing>`;
invalid labels use `<unknown>` in label tables. Tables include excluded rows.
`n_valid + unknown_excluded == n_total`; each route's correct/wrong/unknown
sum equals its route count. Route rates use valid pairs; correctness rates
and coverage use the route count. Counts are rows, not unique IDs/findings or
human-reviewed samples; no human review is claimed.

Costs reuse `summarize_route_errors`: each over-route contributes
`max(0, selected_cost - label_tier_cost)` to wasted cost and the signed
difference to net delta. Negative deltas cannot cancel positive waste.
Costs must be finite nonnegative numeric USD observations. Known subtotals
remain available with partial coverage; full totals are null if any cost pair
is missing. Empty observed sets/totals and zero-denominator rates are null,
not invented zeros. Correctness coverage is independent of cost coverage.

## Week07:14–20 scope

Supports the two-error/unequal-cost distinction, per-source rates and the
non-monotonic investigation. An under-route is a routing-label mismatch,
**not necessarily a model error**. Even observed wrong answers do not prove
that routing caused the error or that a stronger tier would have fixed it.
This helper complements, and does not replace/rewrite, AP034/AP059 review
packets/notebook or AP051 non-monotonic evidence.

**Real manual review of 30 under-route and 20 over-route cases remains
unfinished.** No real test-set conclusions, empirical quality estimates, or
completion of week07 checklist are claimed by these synthetic-only tests.

Validation: `.venv/bin/python -m pytest tests/test_route_error_impact.py tests/test_error_analysis.py`.
