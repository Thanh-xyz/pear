# LLMRouter usage-marker contract (offline)

Both `extra.usage_missing` and `extra.prior_attempt_usage_unknown` accept only
builtin booleans or `None`; an absent key behaves like `None`.

| Marker | Interpretation |
| --- | --- |
| absent / `None` / builtin `False` | Does not mark usage unknown |
| builtin `True` | Marks usage unknown |
| Anything else, including `0`, `"false"`, `[]`, NumPy values and custom objects | Conservatively unknown |

Classification uses identity, never payload truthiness, equality, stringification
or numeric coercion. An invalid marker is not a response error and does not
change valid difficulty routing. Existing response-error fallback remains intact.

`usage_missing` suppresses all three token counts and cost (`None`/JSON `null`).
`prior_attempt_usage_unknown` suppresses cost only, retaining known current-call
tokens. Latency is independent. Neither marker converts unknowns to zero.
Absent markers still require valid numeric measurements; they do not manufacture
known usage. Summaries retain known cost subtotals but total cost stays `null`
when any call has unknown cost.

## Reproducible fake-client example

```python
import json
from unittest.mock import Mock
from src.routers.llm_router import LLMRouter

client = Mock()
client.generate.return_value = {
    "text": '{"difficulty": 1}',
    "input_tokens": 11, "output_tokens": 5, "thinking_tokens": 2,
    "cost_usd": 0.125, "latency_s": 0.5,
    "extra": {"prior_attempt_usage_unknown": []},  # invalid => unknown cost
}
router = LLMRouter(client_factory=lambda tier: client, examples=())
tiers, rows = router.route_with_telemetry(["synthetic"], 0.5)
assert tiers == [0]
assert rows[0]["input_tokens"] == 11
assert rows[0]["cost_usd"] is None
client.generate.assert_called_once()
json.dumps([rows, router.telemetry_summary()], allow_nan=False)
```

Run the regression suite from the repository root:

```sh
.venv/bin/python -m pytest tests/test_llm_router_usage_marker_domain.py tests/test_llm_router.py tests/test_llm_router_nested_error_contract.py
```

All values above are synthetic, not measured API prices, usage or latency.
No live API, credentials, validation set or benchmark is required or verified.
This covers only the offline telemetry contract of week04 router cost/latency;
the live/validation checkbox must remain open.
