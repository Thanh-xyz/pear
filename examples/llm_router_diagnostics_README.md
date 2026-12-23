# LLMRouter: offline rating/fallback diagnostics

AP096 adds a pure pandas summary; it does not change parser, routing, AP064
comparison tables, runtime clients or labels. **The example is synthetic, not a
val result, a model benchmark, evidence of local quality, or verified pricing.**

Run the following Python block from the repository root with `.venv/bin/python`
(or paste into a notebook). It injects fake clients: no API, default client,
credentials, model download or real dataset is needed.

```python
from eval.llm_router_diagnostics import summarize_llm_router_observations
from src.routers.llm_router import LLMRouter

questions = [f"Synthetic question {i}" for i in range(6)]
records = []
for router_tier, latency in (("local", 0.2), ("flash", 0.4)):
    replies = iter([
        {"text": '{"difficulty": 1}', "cost_usd": 0.01, "latency_s": latency},
        {"text": '{"difficulty": 4}', "cost_usd": 0.01, "latency_s": latency},
        {"text": '{"difficulty": 5}', "cost_usd": 0.01, "latency_s": latency},
        {"text": '{broken', "cost_usd": 0.01, "latency_s": latency},
        TimeoutError("synthetic failure"),
        {"text": '{"difficulty": 3}', "cost_usd": 123, "latency_s": latency,
         "extra": {"usage_missing": True}},
    ])

    class FakeClient:
        def generate(self, prompt):
            response = next(replies)
            if isinstance(response, Exception):
                raise response
            return response

    client = FakeClient()
    router = LLMRouter(router_tier=router_tier,
                       client_factory=lambda tier: client, examples=())
    tiers, observations = router.route_with_telemetry(questions, threshold=0.5)
    for i, (chosen, observation) in enumerate(zip(tiers, observations, strict=True)):
        records.append({"id": f"synthetic-{i:03d}", "source": "synthetic",
                        "split": "synthetic", "chosen_tier": chosen,
                        "observation": observation})

table = summarize_llm_router_observations(records)
print(table[["router_tier", "n_total", "n_valid_rating", "n_parse_error",
             "n_client_error", "n_fallback", "cost_usd_known_subtotal",
             "cost_usd_unknown_count", "cost_usd_strict_total",
             "latency_s_coverage", "latency_s_p50", "latency_s_p95"]].to_string(index=False))
```

Each group has 6 observations: 4 valid ratings, 1 parse error, 1 client error,
2 Pro fallbacks. Ratings 4–5 select Pro normally, **not** as fallback.
All four count rates expose their denominator (`n_total`, including failed
calls). Known synthetic cost subtotal is 0.04 per group, 2 costs are unknown,
so strict total is `None`; latency coverage is 5/6. Synthetic p50/p95 are 0.2s
for local, 0.4s for flash. These constants are fake response metadata, not timing.

## Input and interpretation

- Join original ID/source/split to the request-local `tiers, observations` with
  equal-length, order-preserving alignment (`zip(..., strict=True)`); do not
  recover observations from mutable global history. IDs must remain strings.
- One invocation summarizes **one run/configuration/threshold**. For multiple
  runs, call separately and retain run identity externally. Scope is exactly
  `(source, split, observation.router_tier)`; duplicates within scope are rejected.
  Different sources/splits/router tiers never share an aggregate row.
- Compare local/flash only on identical ID scopes and configuration. The helper
  groups what it receives; it does not silently intersect, enforce paired
  coverage, rank routers, judge rating correctness or choose a threshold.
- `chosen_tier` is the actual integer 0/1/2 returned by the runtime. Fallback
  requires an explicit parse/client failure and actual Pro selection; a valid
  difficulty selecting Pro (even due to a threshold) is never an error fallback.
  Inconsistent/missing rating/error flags and non-Pro failure rows are rejected.
- Cost, latency and token measurements accept missing keys or `None` as unknown;
  booleans, negatives, NaN, infinities and numeric strings are rejected. Token
  counts must be integers; valid counts and their sums remain exact Python
  integers even beyond float range (for example, `10**1000`). Cost/latency
  outside finite float range and non-finite cost aggregates raise `ValueError`.
  Do not pass through a float-coercing DataFrame that
  converts missing values to NaN; keep original observation mappings.
- Each measurement exposes known/unknown counts and coverage. Cost and each
  token field expose known subtotal (`None` if none known) and strict total
  (`None` unless complete). Zero metadata is known zero, not unknown. Token
  fields remain separate; output and thinking tokens are never added together.
- Latency p50/p95 use NumPy's default linear percentile on **known values only**,
  including failed calls when recorded. All-unknown latency gives `None`.
  These are router-only overheads, excluding solving, queueing not in metadata,
  verified invoices and retry costs not already represented by observations.
- Empty input yields a schema-preserving empty table, not invented zero costs.
  Runtime sanitization may already have replaced bad telemetry with `None`;
  diagnostics cannot reconstruct it or audit the underlying billing/usage.

No real validation run has been executed; week04 validation remains pending.
