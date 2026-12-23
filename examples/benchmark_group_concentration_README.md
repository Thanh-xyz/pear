# Three nominal groups, unequal sizes (AP340)

Offline synthetic sensitivity only; not a real benchmark or evidence of population
coverage. No input dataset, model client, gold, split or threshold is used/changed.
Production [`compare_paired_benchmarks`](../eval/benchmark_paired.py) is unchanged.

```bash
.venv/bin/python examples/benchmark_group_concentration_offline.py --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP340/example
.venv/bin/python -m pytest tests/test_benchmark_group_concentration_offline.py tests/test_benchmark_cluster_degeneracy_offline.py tests/test_benchmark_paired.py -q
```

## Locked design and estimand

| Synthetic group | Delta accuracy (right − left) | Delta USD per ID |
|---|---:|---:|
| gain | +1 | +0.125 |
| neutral | 0 | 0 |
| loss | −1 | −0.125 |

Balanced sizes are **4/4/4** and concentrated sizes **8/2/2** (both 12 IDs,
three nominal groups). The extension **16/2/2** retains existing IDs and adds
eight gain IDs, not groups. All outcomes are fully observed; both metrics use
the same pairs. Independence of groups is an assumption, not something shown
by string group labels. ID and group IDs remain strings.

Output reports n_ID, n_group, each group size, largest share and
**HHI = sum_g (n_g / n_ID)^2**. HHI describes size concentration, **not a proven
independent sample count** (nor an estimate of effective independent observations).
Balanced HHI is 1/3; concentrated HHI is 1/2.

The production estimand is the ID-weighted mean paired delta, NOT the unweighted
mean of three group means. Thus accuracy delta changes **0 → 0.5** and cost
delta **0 → 0.0625 USD/ID** when gain becomes larger. This is a row-weight change,
not evidence that the gain group improved. Increasing to 16/2/2 changes point
estimates again; do not interpret this comparison as a pure uncertainty effect.

## Finite resampling reference versus Monte Carlo CI

Each replicate selects three groups uniformly with replacement and includes
every ID in each selected group, repeating all members on repeated selections.
Its delta is `sum(selected group delta totals) / sum(selected group sizes)`.
The reference enumerates all **3^3 = 27 ordered selections**, each probability
1/27, preserving multiplicities. Reused tiny-fixture reference:
[`exhaustive_reference`](benchmark_cluster_degeneracy_offline.py).
Tests independently compute ratios from locked sizes and deltas, then inject all
27 selections into the existing production sampler to check aggregation and
linear quantiles without changing production code.

Output retains the full 27-draw distributions, their population SD (`ddof=0`),
resampling means (not necessarily the observed point estimate), centered
percentiles, finite-list linear quantiles and inverse-CDF distribution percentiles.
Production uses 4096 Monte Carlo draws, seed 340, with linear sample quantiles.
Those approximate the finite law's percentiles, **not** necessarily the linearly
interpolated quantiles of a single 27-element enumeration.

An important counterexample to “more concentration always changes CI width”:
the all-gain and all-loss draws each have probability 1/27 > 2.5%. Thus exact
inverse-CDF 95% endpoints remain **[−1, 1]** for accuracy and **[−0.125, 0.125]**
for cost across all three scenarios. Interior draws, SD, centered endpoints and
finite-list linear quantiles can change even when these endpoint widths do not.
No entire difference in uncertainty should be attributed to concentration alone:
the weighted mean and distribution both change in this design. Three assumed
independent groups remain very little information; no coverage claim is made.

Tests cover row permutation, arbitrary group renaming (exact distribution,
not identical finite seeded draws after canonical group order changes), and
additional IDs without additional groups. The example and tests block socket
connections and pandas dataset reads. Fixtures are constructed in memory;
there is no test-set input option. Real test-once benchmark remains out of scope.
