# Single-batch difficulty replay (AP108)

Run offline from the repository root:

```bash
.venv/bin/python -m examples.llm_router_threshold_replay_offline
.venv/bin/python -m pytest tests/test_llm_router_threshold_replay_example.py tests/test_llm_router.py
```

The immutable synthetic fixture contains seven unique string IDs: difficulty 1–5,
malformed JSON, and a raised client timeout. `collect_batch` calls the real
`LLMRouter.route_with_telemetry` once on this batch with an explicitly injected
fake client (seven generate attempts). No default client, API, configuration,
key, model download, or solver is used. Few-shot examples are disabled.

The locked batch serializes request-local observations and original telemetry;
`replay_batch` only consumes this snapshot. Its pandas table preserves input ID
order and null difficulty and compares fixed mapping with five thresholds:
0, 0.25, 0.5, 0.75, 1. Fixed mapping is 1–2 → local (0), 3 → Flash (1),
4–5 → Pro (2). Replay uses existing **uncalibrated heuristic scores**, not
empirically calibrated correctness probabilities: choose the cheapest eligible
tier with score >= threshold, otherwise Pro. Client/parse failure always falls
back to Pro, including at zero; it is not a difficulty-5 judgment or gold label.
The 0.5 value is an example/parity reference, not a production setting change.

The order-sensitive fixture SHA-256 covers canonical JSON (sorted keys, compact
separators, UTF-8) of all input/reply records, including failure flags. The CLI
prints the hash, actual batch call count, and zero replay calls. Original batch
telemetry is reported **once**, not multiplied by the number of thresholds.
Missing cost, tokens and provider latency remain null; the router's
`known_router_cost_usd` is only its partial-known sum, never a real total price.

Tests separately compare every threshold (plus two boundary-adjacent values)
against the real router using independent fake-client verification runs. These
oracle calls are test-only, not part of replay or the reported seven-call batch.
Tests block socket connection, DNS and the default router client factory, check
ID validation/order, permutation, empty batches, invalid/duplicate thresholds,
and forbid generation or re-rating during replay.

Scope: week04 line 33 offline example/verification only. This does **not** finish
line 34 validation evaluation, select a deployment threshold, measure solver
accuracy, or reproduce AP096 diagnostics / AP101 overhead tables. Production
modules and existing tests are unchanged. Independent review remains required.
