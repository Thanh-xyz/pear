# AP413 — cascade unknown-usage accounting (synthetic/offline)

Scope: self-consistency and self-verify generator metadata, including every
generation and verification call. This is an accounting regression fixture,
not a measured cascade benchmark, pricing assertion or correctness assessment.

## Metadata contract

The injected generator returns `(text, metadata)`; metadata is a `Mapping` or
`None`. `latency_s` and `cost_usd` are top-level measurements. Either truthy
`usage_missing` or `prior_attempt_usage_unknown` overrides numeric `cost_usd`
(even a default zero) and makes that step's cost and the aggregate cost `None`
(`null` in JSON). Supported flag locations:

- Flattened: `{"cost_usd": 0, "usage_missing": True}`.
- Retained client extras:
  `{"cost_usd": 0.02, "extra": {"prior_attempt_usage_unknown": True}}`.

Both locations are checked; a false flag at one location cannot mask a true
flag at the other. Nested `extra` is inspected only when it is a Mapping;
read-only and non-truth-testable Mapping containers remain supported. This
does not change the outer Mapping/None boundary or introduce response-object
support into the generator's tuple contract.

`src/llm_client.py` carries the flags in `LLMResponse.extra`; its retry path
also retains `successful_attempt_cost_usd` and `usage_scope`. As in
`src/routers/llm_router.py`, usage missing OR unknown prior attempts means
unknown complete spend. A successful final attempt cannot account for prior
attempt charges; this change never uses its cost to fill the gap. Adapters
must preserve the flags (nested or flattened); discarded flags cannot be
recovered here. No driver changes are included.

Without an unknown flag, an observed finite nonnegative cost remains valid,
including genuine zero. Missing/invalid numeric costs remain unknown as before.
Latency is independent of these cost flags. Voting, verify verdicts, tier
escalation, prompts, call count and answer selection are unchanged.

## Reproduce

From repository root:

```bash
.venv/bin/python -m pytest tests/test_cascade_unknown_usage_cost.py tests/test_cascade_router.py tests/test_cascade_telemetry.py tests/test_cascade_metadata_container.py
git diff --check
```

The new tests inject scripted generators and block socket connections. They
compare flagged runs with otherwise identical baselines at every call position,
including early acceptance and Pro fallback. All costs/latencies are synthetic;
actual provider prices, billed cost, usage and live latency remain unknown.
This closes only the offline week04 accounting contract, not the real cascade
run or validation checklist item. No thresholds, gold or routing labels change.
