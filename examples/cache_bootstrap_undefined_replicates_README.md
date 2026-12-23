# AP558 — Undefined bootstrap replicates (offline)

Run from the repository root:

```bash
.venv/bin/python examples/cache_bootstrap_undefined_replicates_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/cache_bootstrap_undefined_replicates_offline.ipynb
```

The notebook imports the example; the example calls the unmodified production
`eval.cache_group_uncertainty.bootstrap_cache_groups`. No network, real labels,
cache execution, threshold selection or gold/split changes are involved.
The three one-pair groups are a correct hit, a paraphrase miss and a negative
miss. All fixtures are **synthetic / not_reviewed**. Seed 42 and a literal
27-by-3 group-draw schedule lock the independent count-table reference.

For slides/week 8: show the table's **point denominator**, **27 attempted
replicates**, **metric-specific valid replicates**, and **undefined fraction**
together. Correct-hit precision is defined in 23/27 replicates; negative-based
false-hit rate is defined in 19/27. Their percentile intervals are conditional
on those defined subsets, not on all attempted replicates. All-pair rates are
defined in every replicate. The all-miss control retains precision and CI as
`None` (zero valid replicates), not zero.

The deliberately labelled zero-filled alternative changes sparse-hit precision
CI from [1, 1] to [0, 1]. It changes the reported quantity; it is **not** a
default repair. The zero false-hit CI here only reflects a tiny constructed
fixture with no observed false hits. It is **not cache safety certification**,
evidence of rare-error coverage, answer equivalence, or a substitute for real
evaluation. This task measures neither latency nor cost and does not repeat
group-unit/cost-weighting studies. No shared report/checklist is updated.
