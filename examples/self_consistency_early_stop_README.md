# Prefix self-consistency — offline only (AP295)

Run from the repository root:

```sh
.venv/bin/python -m examples.self_consistency_early_stop_offline
.venv/bin/python -m pytest tests/test_self_consistency_early_stop_offline.py
```

This standalone simulator compares an immutable, tier-indexed response tape with
the real `run_self_consistency_cascade` (which always samples all k votes).
It imports the current answer normalizer and telemetry aggregators. It does not
change `src/routers/cascade.py`, model configuration, thresholds, or routing labels.

## Proof domain and stopping certificates

Only integer `k >= min_votes > k/2` is supported; other configurations raise before
dispatch. With n observed votes, r=k−n remaining slots and largest nonempty count c:

* If c ≥ min_votes, that answer is the unique possible qualifying winner, since
  two qualifying counts would require more than k slots. Accept now.
* If c+r < min_votes, no observed candidate can qualify; an unseen candidate has
  at most r ≤ c+r votes. Escalate now from local/flash.
* Otherwise continue. Empty votes consume slots but never count as answers.

Terminal pro is deliberately special: if consensus is impossible, keep sampling
through k to preserve the production **last-pro-response fallback**. Looking up
that last answer on the tape without dispatch would hide an oracle. Pro may stop
early on consensus only. Acceptance and fallback are reported separately; final
pro output alone is not evidence of consensus. No gold is used for stopping.

## Scope and accounting

The pandas enumeration covers all 27 k=3 and 243 k=5 strings over two answers and
empty votes, separately at local, flash and pro (810 comparisons). Earlier tiers
are rejecting empty tapes and later tiers have unanimous votes. This is exhaustive
per-tier sequence coverage, not enumeration of every three-tier Cartesian product.
Separate tests exercise multistage paths, larger thresholds, normalization, wrong
but unanimous answers, missing telemetry and paths with no savings.

Only dispatched prefix entries enter traces, cost and cumulative sequential latency.
All fixture telemetry is synthetic and heterogeneous by tier/index, not measured
wall time, usage, verified pricing or billed cost. Missing telemetry stays null;
known partial latency and unknown counts use the existing production aggregator.
Savings in an unknown total remain null, not zero. Token usage is unknown.

Equivalent decisions **on a fixed tape** do not imply real model outputs remain
the same under skipped calls, shared RNG, batching, concurrency or provider state.
Consensus is not correctness. This closes only offline budget/latency evidence;
it does not integrate early stopping or close the real cascade/live-week checklist.
