# Offline chain paired bootstrap (AP104)

`eval.chain_paired_bootstrap.compare_chain_paired_bootstrap` connects the public
AP055 identity comparison to AP060 whole-group bootstrap without modifying AP055,
AP063 or the bootstrap implementation. It never calls a model or reruns a runner.

```python
from eval.chain_paired_bootstrap import compare_chain_paired_bootstrap

# Synthetic fixture only: not evidence that any chain is better.
records = [
    dict(split="synthetic", id="001", config="C0", correct=False,
         final_text="synthetic", cost_usd=0.01),
    dict(split="synthetic", id="001", config="C2-mix", correct=True,
         final_text="synthetic", cost_usd=0.02),
]
manifest = [dict(split="synthetic", id="001", group="external-group-1")]
result = compare_chain_paired_bootstrap(
    records, left_config="C0", right_config="C2-mix",
    group_manifest=manifest, seed=42, n_bootstrap=1000,
)
```

For pre-existing JSONL use `eval.chain_eval.load_chain_records` (strict public
loader) and pass the resulting records. Supply the manifest separately as rows
of `split`, verbatim string `id`, and nonblank string `group`. All input records,
including unselected configs and unmatched IDs, need a manifest entry. Extra
manifest identities are allowed and validated. Duplicate keys are rejected even
when their groups agree; conflicting assignments cannot be hidden by config or
mode because neither is part of the manifest key. Groups must be independently
justified external sampling units, never inferred from content/source/labels.

Each `rows` entry is a **separate (split, mode)** result with `comparison` and
`bootstrap`. Mode/tutor_mode aliases use the public contract; null is not full.
No hint/full or cross-split pairing, and no pooled CI, is produced. The same
group name in different strata never joins their resamples. This does not audit
whether the externally supplied groups or dataset splits are scientifically valid.

- `comparison` reports matched/graded/error/unknown counts, left/right match
  coverage, descriptive latency and pairwise outcomes.
- `bootstrap.accuracy` and `.cost` report right-minus-left deltas, percentile
  CI95, eligible pair/group counts, side-known counts and coverage against both
  matched pairs and the identity union. Their complete-case denominators differ.
- Error/unknown grades are missing, not false. Known error/unknown cost is still
  measured spend. Unknown cost is not zero and partial spend is not total cost.
- Existing bootstrap samples whole eligible groups with replacement, retaining
  all metric-complete members and weighting the resulting mean by ID, not group.
  Filtering incomplete members does not make remaining group members independent.
- Empty eligible populations yield null delta/CI; one group gives a degenerate
  CI, not certainty. No latency CI, multiple-comparison correction or significance
  decision is added. Canonical ordering and seed make output reproducible.

CI only describes the input logs under these sampling assumptions. Synthetic
tests and this single-group example **do not prove a chain is better**, close a
real-data benchmark, or authorize reading held-out labels/model execution.

Checks: `.venv/bin/python -m pytest tests/test_chain_paired_bootstrap.py
tests/test_chain_comparison.py tests/test_benchmark_paired.py`.
