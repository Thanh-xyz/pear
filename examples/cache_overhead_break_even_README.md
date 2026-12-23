# AP314 — Generation savings are not end-to-end latency savings

Run offline from the repository root:

```bash
.venv/bin/python -m examples.cache_overhead_break_even_offline
.venv/bin/python -m pytest tests/test_cache_overhead_break_even_offline.py -q
```

Uses real `SemanticCache.get/put` and `ProxyPipeline.answer`, with an observed
encoder, constant fake Flash router and deterministic fake client. The fresh,
empty cache and disabled cache receive identical schedules. Three orthogonal
vectors prevent false hits; one paraphrase has the same vector, number signature
and answer as the sum question. No sweep of precision or repetition is performed.
Network and default client factories fail closed. No production source is changed.

## Ledger and explicit assumptions

Each actual encoder, lookup, generation, router and put call appends an event with
request ID. Encoder phase distinguishes `get` from `put`. Durations are **assumed**:
encoder 80 ms, lookup 10 ms, generation 100 ms, router 5 ms, put 2 ms.
Lookup and put durations **exclude** nested encoder time to prevent double counting.
Events denote observed invocations, not timed intervals; the additive model is serial,
without concurrency, queuing, retries, cascade, persistence, network or initialization.
Generation's 100 ms is a hypothetical service duration, not a measured network call.
No sleeps, clock patching or modification of production latency fields is used.
The example deliberately does not publish pipeline host timings as model latency.
Real token usage, prices, money saved and measured end-to-end latency remain `null`.

| Schedule | N | exact / semantic / miss | encoders on/off | generations on/off | assumed on/off ms | saved ms |
|---|---:|---|---|---|---|---:|
| low | 5 | 1 / 1 / 3 | 6 / 0 | 3 / 5 | 851 / 525 | -326 |
| high | 20 | 16 / 1 / 3 | 6 / 0 | 3 / 20 | 1001 / 2100 | 1099 |

The first empty-cache miss encodes only at put; subsequent populated-cache misses
encode at get **and** put. Exact hits do not encode, semantic hits encode once.
Thus assuming one encode per request would be incorrect. Tests pin these observations
so implementation changes require reconsidering the model, not silently reusing it.

## Break-even algebra (specific to these assumptions)

Let N=requests, H=hits, M=N-H>=1, S=semantic hits, E=encoder calls.
With an initially empty cache, successful single-generation misses, no supplied
embeddings, no eviction and no errors: **E=2M+S-1**. Let e,l,g,r,p be exclusive
encoder/lookup/generation/router/put durations. Then:

* T_off = N(g+r)
* T_on = Nl + Ee + M(g+r+p)
* saved = H(g+r) - Nl - e(2M+S-1) - Mp

For fixed semantic fraction among hits q=S/H and h=H/N, strict time savings require:

**h > h_star = (l+2e+p-e/N) / (g+r+e(2-q)+p)**.

This threshold depends on N and hit mix, not just total hit rate. Equality is break-even;
a threshold above 1 is unattainable, and a zero denominator returns `null`.
The continuous threshold need not be realizable by an integer schedule. Tests reconcile
the formula with event totals, check the algebraic boundary, and show the sign reversal.
It is not a universal cache-performance prediction or evidence of provider cost savings.

## Checklist scope

* [week05:58](../docs/templates/weeks/week05.md#L58): hit/miss latency interpretation only;
  **does not establish hit latency below 50 ms** (even a synthetic lookup-only number cannot).
* [week06:34](../docs/templates/weeks/week06.md#L34): distinguish avoided generations from
  monetary or elapsed-time savings. Baseline here is paired cache-off Flash, **not always Pro**.
* [week06:52](../docs/templates/weeks/week06.md#L52): real wall-clock with router + network
  remains open; fake router and assumed generation time are not that benchmark.

Links' `L` fragments identify original brief line references, not stable Markdown anchors.
Only the offline interpretation/accounting subtask is addressed; production benchmarks,
quality on real traffic, concurrency effects and dollar pricing remain unverified.
