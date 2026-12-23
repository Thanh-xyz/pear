# AP513 — top-level response.error (offline)

`LLMRouter` classifies the top-level marker without invoking arbitrary marker
truthiness, string conversion or representation. Missing/None/False, empty
strings, empty Mappings and empty built-in list/tuple/set/frozenset/bytes/bytearray
mean no error. True and nonempty supported markers produce `client_error`.
Unsupported types (including numeric zero and ndarrays), inaccessible markers,
or failures to read marker length also produce the fixed `client_error` category.
Mapping subclasses may override truthiness: only their length is inspected,
inside an exception boundary. Other container subclasses are unsupported.

Error responses ignore even valid difficulty JSON and fall back to Pro. Marker
contents and exception messages are never copied into observations. Known cost
and latency remain available; usage flags still make usage/cost unknown as before.
The AP459 nested `extra.error` contract is unchanged: unsupported nested types
remain ignored, not reclassified using the top-level contract.

Offline regression command:

```sh
.venv/bin/python -m pytest tests/test_llm_router_top_error_boundary.py tests/test_llm_router.py tests/test_llm_router_nested_error_contract.py tests/test_llm_router_usage_mapping_contract.py tests/test_llm_router_factory_preflight.py -q
```

Tests exercise object/Mapping responses, all three prediction/routing APIs,
hostile marker conversion methods, ambiguous ndarray truthiness, usage flags,
ordered mixed batches and safe summary counters. No API or validation data is
used. Evidence applies only to offline error handling in R5 week04:31–34, not
real-validation completion. AP513 artifacts contain before/after test results.
