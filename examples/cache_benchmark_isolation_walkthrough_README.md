# Cold/warm cache initialization — offline walkthrough (AP690)

Open `notebooks/cache_benchmark_isolation_walkthrough_offline.ipynb` and Run All.
It imports AP140's harness; the view helper only observes and reconciles events,
without changing cache policy, capacity, request schedule or cost weighting.
Only three synthetic fixtures and fake clients are used. No val/test data,
provider, live runner or labeling ledger is accessed. Network calls fail closed.

Each configuration/arm gets its own cache, in-memory request store and fake
client. Both arms begin empty with zero hit/miss counters. Warm-start then
executes its declared one-request warm-up, separately from five evaluation
requests. No-cache also executes warm-up, but retains no entry and performs no
cache lookups. Thus event misses/backend calls are not disabled-cache counters.
Warm-up cost and calls are visible but excluded from evaluation denominators.

Cold vs warm estimates different initialization conditions, not a fair claim of
one universally faster configuration. Compare configurations within a declared
arm on the same five requests. Warm evaluation alone excludes preparation cost;
use all-phase backend calls when discussing setup-inclusive resource accounting.
The two existing harness configuration-order repetitions are isolation checks,
not independent samples, a request-order experiment, or a statistical benchmark.

Tables show actual observed entries, counters, backend calls and request-store
counts; hashes identify code and fixtures. Only cost is modeled/synthetic; real
cost and measured latency remain null. The fake client's fixed latency is not a
measurement. Seed: not applicable (deterministic fixtures/hash encoder).
No human review occurred: review status is `not_reviewed`.

Reproduce locally from repo root:

```sh
.venv/bin/python -m pytest tests/test_cache_benchmark_isolation_walkthrough_notebook.py tests/test_cache_benchmark_isolation_offline.py -q
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/cache_benchmark_isolation_walkthrough_offline.ipynb
```

Tests run a fresh kernel with network denied, verify actual display payloads and
hash/denominator reconciliation, and reject cold/warm relabeling or backend-call
tampering. AP6076 explicitly includes/reviews the existing
`notebooks/cache_benchmark_isolation_view.py` helper in its authorized scope;
the helper delegates replay and phase aggregation to the existing AP140 harness.
Regression checks parse all four actual HTML tables (including provenance),
compare every header/index/value with replay evidence, and reject output-only
mutation of every data cell, dropped rows and reordered rows. Saved HTML is
checked too, independently of the fresh-kernel outputs. No plots are required:
the three accounting tables and provenance table preserve exact units.

Scope: closes only offline explanation/reproduction for week05:55,58 and prepares
the initialization/denominator protocol for week06:49–54. Real latency/cost,
simulation-to-live agreement and the one-time real test benchmark remain OPEN.
This task does not authorize or trigger that benchmark.
