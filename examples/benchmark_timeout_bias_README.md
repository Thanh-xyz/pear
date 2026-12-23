# AP221 — Timeout survivorship bias (synthetic, offline)

This standalone harness illustrates selection on completed requests. It does not
change the production benchmark schema/API or read real val/test logs. No API,
sleep, measured runtime, test-once, router or model configuration is involved.
The absent files named in the brief are new deliverables, not missing inputs.

## Run / fixture contract

```sh
.venv/bin/python examples/benchmark_timeout_bias_offline.py
.venv/bin/python examples/benchmark_timeout_bias_offline.py --fixture synthetic.json
.venv/bin/python -m pytest tests/test_benchmark_timeout_bias_offline.py -q
```

The default `synthetic_fixture()` builds a JSON-serializable fixture. A supplied
JSON must use envelope `fixture_kind: "synthetic_timeout_bias_v1"` and `records`.
The marker is an explicit declaration, not a proof of provenance: callers must
not pass real logs. Each row has string `id`, string `config_name`, explicit
`transport_status` (`success`, `timeout`, `transport_error`), optional numeric/null
`elapsed_ms`, boolean/null `correct`, and numeric/null `cost_usd`. Numeric values
are finite and nonnegative; booleans are not numeric telemetry. Missing numeric
fields remain unknown. JSON NaN/infinity are rejected, not silently normalized.
Every configuration must have exactly the same unique IDs. A row is one attempt,
with no retries or ID coercion; duplicate config/ID keys are rejected. An empty
fixture returns an empty summary, not invented configurations or rates.

`success` means transport completion, **not correctness**. Completed incorrect
answers remain completed. Unsuccessful requests must have null correctness;
the harness rejects false correctness attached to timeouts/errors instead of
counting those as wrong answers. No gold, route label or answer grading is used.

## Denominators and deterministic reference

Each configuration attempts the same eight synthetic IDs:

| Metric | timeout_heavy | reliable |
|---|---:|---:|
| n_attempted | 8 | 8 |
| n_completed / completion_rate | 3 / 0.375 | 7 / 0.875 |
| n_timeout / n_transport_error | 4 / 1 | 0 / 1 |
| n_latency_known (all attempts) | 7 | 7 |
| n_success_latency_known | 2 | 6 |
| Success-only p50 / p95 ms | 15 / 19.5 | 150 / 195 |
| Observed-attempt elapsed p50 / p95 ms | 1000 / 1000 | 140 / 194 |
| n_correctness_known / n_correct | 3 / 2 | 7 / 6 |
| known_cost_subtotal_usd | 0.032 | 0.072 |
| total_cost_usd | unknown | 0.072 |

Success-only latency makes timeout_heavy look faster while its completion rate
is worse. Including measured elapsed observations also reverses the p50 ranking
in this chosen fixture. This is an illustration, **not a universal relationship**.
No official benchmark metric, accuracy, billing or deployment claim follows.

`n_attempted` includes every row; `n_completed` includes transport successes even
when correctness/latency is unknown. `n_latency_known` counts measured elapsed
across all statuses, including transport errors; `n_latency_unknown` is separate.
Success-only percentiles exclude successes without elapsed; their denominator
is `n_success_latency_known`, not `n_completed`. All-attempt percentiles use only
`n_latency_known`, not all attempted rows. Percentiles use pandas linear
interpolation, no weighting or runtime timing. No observations means null.

Timeout elapsed is **right-censored waiting time**, not the unobserved time a
request would have taken to finish. Observed-attempt quantiles mix completions,
timeouts and error termination; they are NOT uncensored completion quantiles,
SLA estimates, survival estimates or evidence of future success. Missing elapsed
can introduce further selection bias even into the observed-attempt summary.
`n_timeout_elapsed_known` makes measured timeout coverage explicit.

Correctness rate is restricted to graded completed requests and reports its
denominator. Unknown cost stays null, including timeout cost: a known subtotal
is not a total bill. All-unknown cost produces null subtotal AND total, not zero.
Measured zero cost/elapsed remains a legitimate zero, distinct from unknown.

## Scope: week06:52–54

- **52 (acc, cost, wall-clock p50/p95):** supplies offline evidence on denominator
  semantics for completion, correctness, cost coverage and observed elapsed.
  Fixed synthetic elapsed is not an actual wall-clock benchmark measurement.
- **53:** no production run, production figure, or test-once acceptance is claimed.
- **54 (simulation–execution gap):** shows how success selection alone can make
  comparisons misleading; align completion and telemetry coverage before making
  a comparison. This is not another log reconciliation (AP070/AP181) or chain
  simultaneous-tail study (AP208). It establishes neither cause nor magnitude
  of any real simulation–execution discrepancy.

Tests check reference results, paired identity/invalid telemetry, permutation
invariance, no input mutation, all-timeout/all-unknown latency, real zeros, empty
input, unknown costs and fixture-file reading. Independent review and coordinator
tracking updates remain required; real benchmark/test-once is explicitly deferred.
