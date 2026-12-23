# AP268 — paired AP234 replay notebook

Open [`94_llm_paraphrase_stability_offline.ipynb`](../notebooks/94_llm_paraphrase_stability_offline.ipynb)
and Run All with the repository `.venv` kernel from the repository root or `notebooks/`.
Only `examples.llm_paraphrase_stability_offline.run_example` produces replay results,
exactly once per Run All. Production routing, prompt, six training examples, threshold,
fixture and harness remain read-only. Network/default client are forbidden during replay.
No data downloads, credentials, judge, solver or validation API are needed.

## Views and interpretation

- Explicit `group_id` joins pair base/paraphrase; valid and excluded tables remain separate.
- Difficulty changes: **2/3 valid pairs**; tier changes: **1/3 valid pairs**.
- Fallback: **1/8 observation rows**. The malformed response is not valid semantic instability.
- Same-tier rating movement, boundary tier movement, stability and parse failure are shown separately.
- Overhead retains AP234 nulls, `known_count`, `unknown_count`, subtotal and strict total.
  Cost has **0 known / 4 unknown** per variant; strict totals are null. Latency and
  tokens are scheduled synthetic values, not real measurements.
- Input/fixture, identity, few-shot, schedule and per-observation prompt SHA-256 are displayed.
  No random sampling is used; seed is not applicable. All examples are `not_reviewed`.
- Edit `selection` or call `filter_cached(group_id=..., valid_pair=..., status=...)`.
  Filters return independent copies of cached observation rows. `None` means no filter;
  `''` is an exact empty selection. An `ok` observation may belong to an invalid pair;
  use `valid_pair=True` to restrict semantic comparisons. No filter calls the router.
- PNG chart labels distinguish eligible pairs from all observation rows.

Run checks with:

```sh
.venv/bin/python -m pytest tests/test_llm_paraphrase_stability_notebook.py tests/test_llm_paraphrase_stability_offline.py
git diff --check
```

Tests block network/default client, assert a single replay, check AP234 parity,
nonmutating/empty filters, denominators, hash/null provenance, figure semantics,
and saved clean execution counts, HTML tables and PNG output.

**Scope:** finite authored responses demonstrate analysis plumbing only.
`real_paraphrase_robustness=null` and `real_overhead=null`; no real robustness,
model quality or val completion is claimed. Week04 live evaluation and real
router cost/latency remain pending. This is distinct from AP262 same-prompt repeats.
