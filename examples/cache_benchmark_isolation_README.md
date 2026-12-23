# AP140 — cache lifecycle isolation (offline only)

Run from repository root:

```sh
.venv/bin/python -m examples.cache_benchmark_isolation_offline --output data/processed/autopilot/20261222-sol2/artifacts/AP140/manifest.json
.venv/bin/python -m pytest tests/test_cache_benchmark_isolation_offline.py tests/test_cache_namespace_example.py tests/test_demo_tour_offline.py
```

This example uses real `ProxyPipeline`, `SemanticCache`, and a new SQLite
`:memory:` RequestStore **for every configuration, schedule and order**. Router,
encoder, responses and per-generation costs are synthetic. Network socket and
default model-client branches fail closed during replay. No live runner is called;
production modules, routing labels and cache semantics are unchanged.

The predeclared evaluation sequence is `a,b,a,c,b` in both schedules. Cold-start
has no warmup; warm-start uses a separate declared warmup sequence `a`, resolved
only from the fixture in the manifest. This deliberate overlap models an explicitly
warm cache, not held-out accuracy evaluation. Warmup is executed through the same
pipeline and recorded separately, never included in the five-request evaluation
denominator. Warmup is not copied from an earlier configuration's cache or output.
Even the no-cache control executes the warmup, with its generation cost reported
separately. Fixture IDs, per-fixture hashes and the full fixture hash are retained.

Two controls (`router_no_cache`, `router_cache`) share the same synthetic Flash
router and single-step configuration. Both orders are replayed for each schedule.
Expected evaluation counts per order:

| Configuration | Schedule | Hits | Misses / generations | Fake cost USD |
|---|---|---:|---:|---:|
| no cache | cold or warm | 0 | 5 | 0.05 |
| cache | cold | 2 | 3 | 0.03 |
| cache | warm | 3 | 2 | 0.02 |

Warm-start additionally costs one fake generation (0.01) per configuration;
thus its evaluation-only improvement must not be presented as free savings.
Manifest records include per-request phase, order, ID/hash, cache sizes, actual
hit/miss result, actual generation delta and fake cost. Summaries include initial
and evaluation-start sizes, persisted request counts and generation logs. All
non-order run fields must match across opposite orders. Repeated hits are real
cache lookups and must not invoke `generate`. Tests additionally verify distinct
object identities and unchanged input fixtures.

Provider prices, real savings and network latency remain `null`. Unknown fake
generation costs also remain `null` through aggregation, while known zero-call
cache hits retain their legitimate zero generation cost. JSON serialization uses
`allow_nan=False`. No timing comparison is asserted or claimed. This is **not**
evidence of network latency, answer quality, semantic-cache accuracy or actual
monetary savings. It closes only offline cache-control preparation for week 6;
live/validation authorization and the one-shot TEST SET benchmark remain separate.
