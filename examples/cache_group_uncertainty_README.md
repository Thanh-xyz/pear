# Frozen-theta grouped cache uncertainty (AP241)

Run offline: `.venv/bin/python examples/cache_group_uncertainty_offline.py`.
The example uses the existing hand-authored **synthetic** fixture, real
`evaluate_cache_thresholds` and `SemanticCache`, then converts lookup results to
JSON-serializable per-pair outcomes. It neither selects theta nor changes any
current evaluator/cache configuration. The illustrative theta is fixed at 0.95,
number guard disabled to expose false and wrong-entry hits. No model/network call.

## Input contract

`bootstrap_cache_groups(records, theta=..., n_bootstrap=2000, seed=42)` accepts
mapping rows or a pandas DataFrame. Each row has a globally unique nonempty string
`id`, explicit nonempty `group_id` identifying its original question, fixed numeric
`theta`, boolean `hit`, boolean `is_paraphrase`, and `entry_correct`.
The last field is boolean on **every hit**, null on misses. It is true only for a
paraphrase retrieved to its normalized target base, not for merely equivalent
answers. Unknown correctness on a hit is rejected, never imputed as false or
silently excluded. Negative-query hits have entry_correct=false even if their
retrieved text equals the supplied base. Group membership is provided by the
caller; it is never guessed from IDs, row adjacency or text similarity.
Use a separate invocation for each split/policy/encoder/configuration. Duplicate
IDs, empty groups and mixed theta values fail closed.

## Metrics and resampling

- `hit_rate`: all evaluated hits / all pairs.
- `false_hit_rate_all_pairs`: **fp / all pairs**, as requested here. Numerator is
  exactly evaluator `false_hits`, i.e. hits on non-paraphrases. Wrong-entry
  paraphrase hits are NOT fp under the pair-target evaluator protocol.
- `correct_hit_precision`: tp / evaluated_hits, including wrong-entry hits in the
  denominator. This is NOT legacy `precision=tp/(tp+fp)`.
- `evaluator_false_hit_rate`: fp / non-paraphrase pairs, supplied separately to
  prevent confusing the all-pair rate with existing evaluator `false_hit_rate`.

Each replicate draws G original-question groups uniformly with replacement and
includes every pair from every drawn group; repeated groups retain repeated
weight. Ratios are pair-weighted, not means of per-group rates. Canonically sorted
groups/IDs plus a local seeded RNG ensure row-permutation invariance. Output gives
point estimates, linear percentile 95% intervals and valid replicate counts per
metric, as well as G, N and event counts. Zero-hit precision is null; zero-hit
replicates do not enter its percentile interval. No valid replicates means null CI.
All-pair hit/false-hit rates remain defined in zero-hit samples.

## Limits

This resamples **frozen retrieval outcomes**, not rebuilt cache corpora or tuned
thresholds. Shared-cache retrieval can couple different groups; this conditional
CI does not account for corpus rebuilding, encoder uncertainty, theta selection,
or distribution shift. One group yields a degenerate interval, not evidence of
certainty; sparse/zero observed errors can also yield misleadingly narrow CIs.
CI is not a safety guarantee, answer-equivalence judgment, or a substitute for
the checklist's 100 real paraphrase/changed-number pairs. Synthetic vectors do
not establish real embedding quality. No latency conclusions. Real pair
generation/model calls remain separately authorized class B work.
