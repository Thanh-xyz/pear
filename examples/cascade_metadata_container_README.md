# Cascade metadata container contract (AP372, offline)

Both `run_self_consistency_cascade` and `run_self_verify_cascade` expect each
generator call to return `(response, metadata)`, where metadata is a
`collections.abc.Mapping` or `None`. Dicts, empty dicts and read-only mappings
(including `types.MappingProxyType`) are valid; mappings are not truth tested
or mutated.

An invalid container raises **`TypeError("metadata must be a Mapping or None")`**.
This includes empty/nonempty lists, strings, tuples, sets, booleans and numeric
scalars. Validation happens immediately after generation, including verification
and terminal pro responses, before interpreting that response for acceptance.
No subsequent sample, verification or tier is dispatched after the exception.
The offending call has already occurred: this is not pre-dispatch validation of
the external client. The exception propagates, rather than returning a successful
result, failed vote, model-error label or routing label 3.

Invalid **structure** differs from missing **values**. `None`, `{}` and mappings
without `cost_usd`/`latency_s` remain valid and produce unknown (`None`) telemetry,
not a measured zero. Existing field-value validation is unchanged: missing or
invalid numeric values remain unknown, while explicit finite nonnegative zero
is valid. Partial latency retains `known_latency_s` and
`unknown_latency_count`; total latency/cost retain existing unknown propagation
and finite-sum overflow checks. Acceptance, voting, trace fields and cumulative
telemetry for valid inputs are unchanged.

Run the mock-only regression suite from the repository root:

```sh
.venv/bin/python -m pytest tests/test_cascade_metadata_container.py tests/test_cascade_router.py tests/test_cascade_telemetry.py tests/test_cascade_result_overflow.py
```

Tests inject invalid metadata at every generation/verification position across
all three tiers, check the exact exception and dispatch prefix, exercise positive
verification verdicts with invalid metadata, and compare valid mapping traces
and totals against dict inputs. No credentials or live API are used.
