# AP408 — Offline cache stampede accounting

Open [the notebook](../notebooks/cache_stampede_accounting_offline.ipynb). It imports
[AP317](cache_stampede_offline.py), without changing the pipeline, cache, RequestStore,
barriers or production policy. Missing notebook/test/README were creation targets,
not missing runtime prerequisites.

From the repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/cache_stampede_accounting_offline.ipynb
.venv/bin/python -m pytest tests/test_cache_stampede_accounting_notebook.py tests/test_cache_stampede_offline.py -q
git diff --check
```

The default N=3 initial requests plus one post-publish request per schedule give:

| Schedule | Requests | Calls/misses | Hits | Hit rate | Final entries | Declared USD |
|---|---:|---:|---:|---:|---:|---:|
| Sequential | 4 | 1 | 3 | 3/4 | 1 | 0.01 |
| Concurrent | 4 | 3 | 1 | 1/4 | 1 | 0.06 |

Each schedule's warm follow-up hits without a new generation or generation cost.
Request IDs are local to schedules. Sorted request rows are not completion order.
Pandas tables reconcile response costs, fake-client calls, persisted rows and proxy
stats; the barrier snapshot shows three cold misses before any publication. The
chart splits initial and warm phases and shows counts and declared USD, never
thread wait time as model latency. Provider prices and production latency remain
unknown/null. Per-request synthetic prices intentionally differ to expose attribution
errors; this is not a production cost-savings estimate. Infrastructure costs are
not measured. All selected examples are `not_reviewed`.

The harness denies network/default inference, uses temporary databases and removes
them before returning. Run All writes only notebook output; no fixed runtime DB or
artifact is created. Input SHA-256 values are printed in the notebook, with no random
sampling (seed null). Tests execute a clean kernel, compare saved accounting to a
fresh execution and AP317, exercise N=2 and N=4, verify per-request cost attribution,
and check cleanup. No sleep establishes correctness.

This completes only the offline cache demonstration in week06:22–28 and the stats
interpretation at :34. Cache consistency is not duplicate-work suppression. No
single-flight implementation, production policy change, real benchmark (:49–54),
model latency/quality evaluation or video demo is included.
