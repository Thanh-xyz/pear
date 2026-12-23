# Offline threshold sweep input units (AP174)

Both selectors in `src/routers/threshold.py` accept a DataFrame or records.
This contract is **selector-specific**, not a universal definition of `cost_usd`:

| Column | Selector unit |
|---|---|
| `cost_mean_usd` | USD/query |
| `cost_usd` | Legacy alias for USD/query; unchanged |
| `cost_total_usd` | USD for `scope_rows` or `n_rows` queries |
| result `cost_per_1k_usd` | USD/1000 queries |

Do not pass arbitrary aggregate `cost_usd` directly: for example,
`eval/simulate.py` emits a **total** from `summarize_observations`, not a mean.
Explicitly rename that field to `cost_total_usd` (keeping `scope_rows`), or
normalize to `cost_mean_usd` before calling a selector. No caller's existing
`cost_usd` semantics are silently changed by this patch. Price-lock/replay
selection in `examples/price_val_lock_replay_offline.py` is separate and unchanged.

All supplied cost columns are checked, not preferentially ignored. Consistency
is checked after conversion to USD/query with `rel_tol=1e-9`, `abs_tol=1e-12`.
Unknown/invalid supplied costs make that row ineligible, even if another cost
column is known. Contradictory finite costs raise `ValueError`, including on
otherwise ineligible rows. USD/1000 conversion overflow also raises.

Supplied counts must be finite positive integers (integral floats accepted for
pandas compatibility, booleans/strings rejected). If both count columns exist,
both must be valid and equal; no truthiness-based fallback. A total always
requires a denominator, including zero totals. These structural checks precede
selection. Unknown/invalid accuracy or threshold rows are skipped, never made
feasible: each must be a non-boolean real finite value in [0,1].

Budget selection keeps accuracy descending, cost ascending, threshold ascending
tie-breaks; target selection keeps cost ascending, accuracy descending, threshold
ascending. No feasible row returns `feasible=False` and null selected metrics.

Verification (synthetic only):

```bash
.venv/bin/python -m pytest -q tests/test_threshold_sweep_units.py tests/test_threshold_router.py tests/test_calibration_nullable_labels.py
git diff --check
```

This closes only the offline input-contract portion of week04:48. It does not
select a production validation threshold or attest week04:50–51 router choice.
