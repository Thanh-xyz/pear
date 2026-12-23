# Same-number semantic-cache notebook (AP278)

Open [`../notebooks/cache_same_numbers_semantics_offline.ipynb`](../notebooks/cache_same_numbers_semantics_offline.ipynb)
with the repo `.venv` kernel and Run All from a clean kernel, at repo root or
inside `notebooks/`. No API, downloads, credentials or model loading are needed.

The presentation module `notebooks/cache_same_numbers_semantics_view.py` calls
the existing `fixture_cases()` and `run_example()` from
`examples/cache_same_numbers_semantics_offline.py`. The latter uses the real
`SemanticCache` with fixed synthetic vectors and its predeclared theta (0.95).
The viewer does not implement cache matching or fit/change a threshold.

Change `GUARD`, `KIND`, `QUERY_ID` (`None` = all) and rerun only the selection
cell to inspect original/variant text, transformation type, fixture relevance,
actual returned entry and hit/miss, cosine and helper outcome. Filtering only
reads detached cached observations; it does not perform a get/put or new run.
Run All intentionally recomputes the helper once for fresh provenance.

The figure always uses all six query pairs per guard. Every bar states
hits/n_pairs, with one pair per kind per guard. A hit is not automatically
correct: helper outcomes compare returned IDs to independent fixture IDs,
never to cosine. Normalized exact controls have a separate denominator
(three entries per guard), excluded from the semantic chart and precision.

Fixture relevance is synthetic and not dataset review. All selections remain
`not_reviewed`. No random sampling is used. The saved output records canonical
fixture SHA-256 and fixed threshold. These constructed counterexamples show
limits of number guarding, not real embedding accuracy, latency or a safe
theta. Only the offline counterexample subtask of week05:55–57 is covered;
real reviewed-pair theta selection remains open.

Validation:

```sh
.venv/bin/python -m pytest tests/test_cache_same_numbers_semantics_notebook.py tests/test_cache_same_numbers_semantics_offline.py -q
git diff --check
```
