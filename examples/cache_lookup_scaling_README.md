# SemanticCache: offline lookup scaling (AP120 / week05)

Run from the repository root (no model, download, API, real data or credentials):

```bash
.venv/bin/python -m examples.cache_lookup_scaling_offline --sizes 16 128 512 --dimension 32 --seed 120 --warmup 3 --repeats 30 --output data/processed/autopilot/20261222-sol2/artifacts/AP120/lookup.json
.venv/bin/python -m pytest tests/test_cache_lookup_scaling_offline.py
```

`run_benchmark(...)` returns a pandas DataFrame. CLI prints the table and exports
JSON (including raw samples, Python/platform and numpy/pandas versions and cache
source hash). Default settings produce nine rows: three sizes × exact hit,
semantic hit, and miss. Each row records dimension, seed, canonical fixture
SHA-256, warmup, one preflight, repetitions, expected entry ID, fixed fixture
theta, linear-interpolated p50/p95 **milliseconds** and raw milliseconds.

## Measurement boundary and reproducibility

- Seeded synthetic vectors reserve orthogonal axes for the target and miss;
  distractors are random in the remaining subspace. Semantic query has cosine
  about 0.995 to entry-0; distractors cannot win. Exact and semantic queries
  retain the same numeric signature; the number guard stays enabled.
- Theta **0.95 is fixture-only**, not selected, tuned or recommended for production.
- Fresh cache for **every size/query-type configuration**, fully populated before
  timing. Preflight, warmup and every measured result are checked for hit status,
  match type and exact returned metadata ID (or no entry for a miss). Checks run
  outside the timing bracket and before aggregation. Wrong results abort.
- Only `start=clock(); result=cache.get(...); end=clock()` is timed. All vector
  creation, conversion, population, preflight and warmup are outside. Precomputed
  embeddings are supplied; a fake encoder raises if called. The public get's
  internal normalization, locking, sorting, counters and internal timer remain
  included. Its reported latency is not used instead of the external bracket.
- Default clock is `perf_counter` in seconds, converted by ×1000. Nonfinite
  timestamps/durations and negative durations fail rather than becoming zero.
  Actual zero duration is permitted for a finite clock-resolution sample.
- Tests use deterministic clock sequences for units/linear percentiles and
  reverse configuration order with new cache objects to verify state isolation.
  Real-clock smoke only checks finite/nonnegative values, never a speed ceiling.

## Interpretation limits

This is a **local, warm lookup-only microbenchmark**, not embedding/network or
end-to-end latency, representative deployment throughput, correctness research,
or evidence of an SLA. Week05's **<50 ms is an anticipated target**, not an
acceptance threshold here; this tool does **not claim that target is met**.
Repeated identical queries and special synthetic distractors are intentionally
controlled, not realistic workloads. Populate can be costly and is not measured.
CPU scheduling, BLAS threading, hardware and warm state affect observed timings;
reversing order cannot remove all machine-level effects. Pin the environment
externally for cross-run comparisons; fixture hashes reproduce inputs, not time.
No SemanticCache/evaluator behavior, production threshold or routing is changed.
