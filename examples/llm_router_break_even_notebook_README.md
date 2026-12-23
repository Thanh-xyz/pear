# AP394 — synthetic break-even presentation

[Notebook](../notebooks/llm_router_break_even_offline.ipynb) presents the unchanged
[AP326 harness](llm_router_break_even_offline.py) and its
[cost assumptions](llm_router_break_even_README.md). No network, API, model
download or real dataset is used. Seed 326 is provenance only: fixtures do not
sample randomness. Saved outputs include harness and fixture SHA-256 hashes.
All examples remain `not_reviewed`.

Run from repository root, using a fresh kernel:

```sh
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/llm_router_break_even_offline.ipynb
.venv/bin/python -m pytest tests/test_llm_router_break_even_notebook.py tests/test_llm_router_break_even_offline.py
git diff --check
```

The six scenarios each have 8 paired requests, 8 router calls, 8 first solves,
1 extra fallback and 8 always-Pro counterfactual calls. Costs use arbitrary
synthetic USD, not provider prices. The 3/8 cheap-attempt witness has baseline
16, first solver 13, gross saving 3, extra fallback 2, benefit before router 1,
router overhead 2, adaptive total 17 and net benefit -1 USD per 8 requests.
The harness predicts break-even at 4/8; its original 2/8, 4/8, 6/8 scenarios
retain net benefits -2, 0, +2. The plot distinguishes gross, before-router and
net benefit; missing usage stays null and is not plotted as zero.

## Week 4 evidence boundary

- [week04:34](../docs/templates/weeks/week04.md#L34): explicitly exposes the
  extra router API call and its cost, but **real router overhead has not been
  measured**. The 0.5 s value is only a fake response field; AP326 does not
  export latency observations, so no aggregate measured latency is claimed.
- [week04:50](../docs/templates/weeks/week04.md#L50): supplies an offline cost
  table and explicit unknown latency/quality fields, **not** a real R1–R7 val
  comparison, optimal-threshold evaluation or completion of this checkbox.
- [week04:51](../docs/templates/weeks/week04.md#L51): **does not choose a main
  router**; real prices, latency, quality, fallback frequency and val savings
  remain unknown. No claim that local or Flash actually wins.

AP379 studies missingness schedules; this notebook instead presents AP326's
paired total-cost break-even sweep without changing audit rules or gold.
