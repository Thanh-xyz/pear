"""Direct-Pro metadata is selected by presence, never mapping truthiness."""
from collections.abc import Mapping
from unittest.mock import Mock

import pytest

from src.routers.base import ConstantRouter
from src.routers.hybrid_cascade import run_hybrid_cascade


class UntruthyMapping(Mapping):
    def __init__(self, payload, *, raises=False):
        self.payload = payload
        self.raises = raises
        self.bool_calls = 0

    def __getitem__(self, key):
        return self.payload[key]

    def __iter__(self):
        return iter(self.payload)

    def __len__(self):
        return len(self.payload)

    def __bool__(self):
        self.bool_calls += 1
        if self.raises:
            raise AssertionError("metadata truthiness must not be evaluated")
        return False


def execute(meta):
    generate = Mock(return_value=("partial answer", meta))
    cascade = Mock(side_effect=AssertionError("no cascade fallback"))
    result = run_hybrid_cascade(
        ConstantRouter(2), "question", threshold=.5,
        generate_fn=generate, cascade_fn=cascade,
        clock=Mock(side_effect=[10., 10.25]),
    )
    generate.assert_called_once_with(tier="pro", prompt="question")
    cascade.assert_not_called()
    assert result["calls_count"] == 1
    assert result["tiers_invoked"] == ["pro"]
    assert result["execution_branch"] == "direct_pro"
    assert result["final_tier"] == "pro"
    return result


@pytest.mark.parametrize("raises", [False, True])
@pytest.mark.parametrize("marker", ["failure", "", False, 0, None])
def test_nonempty_mapping_preserves_error_and_observed_telemetry(raises, marker):
    payload = {"error": marker, "cost_usd": .125, "latency_s": 2.,
               "usage": {"output_tokens": 4}}
    before = dict(payload)
    meta = UntruthyMapping(payload, raises=raises)
    result = execute(meta)
    assert result["answer"] == ("partial answer" if marker is None else None)
    step, = result["trace"]["model_steps"]
    assert step["error"] is marker
    assert step["response"] == "partial answer"
    assert step["usage"] == {"output_tokens": 4}
    assert result["cost_usd"] == step["cost_usd"] == .125
    assert result["model_latency_s"] == step["latency_s"] == 2.
    assert result["router_latency_s"] == .25
    assert result["latency_s"] == 2.25
    assert meta.bool_calls == 0
    assert payload == before
    assert "tier" not in meta and "response" not in meta


@pytest.mark.parametrize("kind", ["none", "dict", "mapping", "raising_mapping"])
def test_missing_or_empty_metadata_keeps_unknown_totals(kind):
    if kind == "none":
        meta = None
    elif kind == "dict":
        meta = {}
    else:
        meta = UntruthyMapping({}, raises=kind == "raising_mapping")
    result = execute(meta)
    assert result["answer"] == "partial answer"
    assert result["router_latency_s"] == .25
    assert result["model_latency_s"] is None
    assert result["latency_s"] is None
    assert result["cost_usd"] is None
    step, = result["trace"]["model_steps"]
    assert step["cost_usd"] is None and step["latency_s"] is None
    if isinstance(meta, UntruthyMapping):
        assert meta.bool_calls == 0
        assert meta.payload == {}
