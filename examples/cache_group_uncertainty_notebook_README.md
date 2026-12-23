# AP250 — frozen cache-group uncertainty notebook

Open [78_cache_group_uncertainty_offline.ipynb](../notebooks/78_cache_group_uncertainty_offline.ipynb)
using the repository Python environment, then **Restart Kernel & Run All**.
Run from the repository root or `notebooks/`. No API, data download, credentials,
or model is needed. Optional ipywidgets supplies a cached scenario dropdown;
without it, call `select_scenario(name)` directly.

The notebook imports `eval.cache_group_uncertainty.bootstrap_cache_groups`.
It never searches theta or implements another bootstrap. Theta 0.95, seed 42,
and 2,000 whole-group draws are fixed. The synthetic, not_reviewed fixture has
three groups of sizes 3, 1, 1, including a wrong-entry hit. Separate frozen
no-hit and no-negative scenarios expose zero denominators. They must not be
pooled as additional independent observations. Fixture and helper SHA-256 are
printed in provenance; null-preserving JSON accompanies the pandas tables.

Tables show group/pair counts, metric definitions, actual denominator, point
estimate, CI95, valid and undefined replicate counts. One three-panel figure
shows unitless proportions, valid/requested counts and null markers. Wrong-entry
paraphrase hits reduce correct-hit precision but are not non-paraphrase false
hits. This distinction is inherited unchanged from the helper. Undefined
replicates are omitted **per metric**, not converted to zeros; intervals are
conditional on the valid replicates. No-hit precision and no-negative false-hit
rate remain null, including their intervals.

Tests:

```bash
.venv/bin/python -m pytest tests/test_cache_group_uncertainty_notebook.py tests/test_cache_group_uncertainty.py
```

The tests execute a clean kernel, check saved outputs, compare the notebook
table against the helper, check nulls, row-order/seed reproducibility, chart
semantics and nonmutating cached selection. In-process execution denies socket
connections and DNS; the separate Jupyter kernel uses local transport and is
not itself network-sandboxed by those monkeypatches.

**Limits:** this is offline presentation evidence only, not 100 real pairs,
latency measurement, answer-equivalence assessment or a safety guarantee.
Shared-cache dependence between groups is not modeled; outcomes and theta are
frozen, and cache contents are not rebuilt in bootstrap. Independent,
representative groups are an assumption, not verified by this fixture. Rare
errors or few groups can make percentile CI degenerate. All real-pair and
deployment-latency results remain unknown.
