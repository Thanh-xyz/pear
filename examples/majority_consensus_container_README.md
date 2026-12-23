# Majority consensus: separate response containers (AP498)

`src.routers.cascade.majority_consensus` counts separate responses, not the
characters of a single response. Pass a list or tuple, for example:

```python
from src.routers.cascade import majority_consensus

assert majority_consensus(["111"]) is None
assert majority_consensus(("111", "111")) == "111"
assert majority_consensus([]) is None
```

Passing `"111"`, `b"111"`, `bytearray(b"111")`, any `Mapping`, or `None`
as the outer container raises `TypeError` before answer extraction. Empty
instances of these invalid types are also rejected. Existing iterable support
is retained; this change does not impose a new list/tuple-only restriction.

Individual responses retain the existing `_answer` behavior: blank/non-string
responses do not vote; nonempty strings still use the existing extraction and
normalization, including its raw-text fallback. Ties retain the first-seen
answer; the minimum-vote threshold is unchanged. This is not necessarily a
strict-majority rule. Invalid `min_votes` still raises `ValueError` first.

Offline regression command:

```sh
.venv/bin/python -m pytest tests/test_majority_consensus_container_contract.py tests/test_cascade.py tests/test_self_consistency_outcomes.py tests/test_self_consistency_tie_order_offline.py
```

These synthetic checks establish only the container contract and regressions,
not real-model self-consistency accuracy, provider usage, or pricing. No model
API calls are required.
