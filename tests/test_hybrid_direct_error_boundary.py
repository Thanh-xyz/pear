"""Offline regression for direct-Pro response errors and callback accounting."""
from types import MappingProxyType
from unittest.mock import Mock

import pytest

from src.routers.base import ConstantRouter
from src.routers.hybrid_cascade import run_hybrid_cascade


def execute(meta, answer="partial text"):
    generate = Mock(return_value=(answer, meta))
    cascade = Mock(side_effect=AssertionError("no implicit fallback"))
    result = run_hybrid_cascade(
        ConstantRouter(2), "question", threshold=.5,
        generate_fn=generate, cascade_fn=cascade,
        clock=Mock(side_effect=[10., 10.25]),
    )
    generate.assert_called_once_with(tier="pro", prompt="question")
    cascade.assert_not_called()
    assert result["execution_branch"] == "direct_pro"
    assert result["final_tier"] == "pro"
    assert result["calls_count"] == 1
    assert result["tiers_invoked"] == ["pro"]
    return result


@pytest.mark.parametrize("container", [dict, MappingProxyType])
@pytest.mark.parametrize("marker", ["provider error", "", False, 0, {}, [], True])
@pytest.mark.parametrize("telemetry", [
    {"latency_s": 2., "cost_usd": .125},
    {},
    {"latency_s": 2.},
    {"cost_usd": .125},
])
def test_error_suppresses_text_but_preserves_trace_and_call_accounting(
    container, marker, telemetry,
):
    payload = {"error": marker, "usage": {"output_tokens": 4}, **telemetry}
    meta = container(payload)
    result = execute(meta)
    assert result["answer"] is None
    step, = result["trace"]["model_steps"]
    assert step["response"] == "partial text"
    assert step["error"] is marker
    assert step["usage"] == {"output_tokens": 4}
    assert step["tier"] == "pro"
    assert result["router_latency_s"] == .25
    assert result["model_latency_s"] == step["latency_s"] == telemetry.get("latency_s")
    assert result["latency_s"] == (2.25 if "latency_s" in telemetry else None)
    assert result["cost_usd"] == step["cost_usd"] == telemetry.get("cost_usd")
    assert dict(meta) == payload  # no callback metadata mutation
    assert "response" not in meta and "tier" not in meta


@pytest.mark.parametrize("meta", [None, {}, {"error": None},
                                  MappingProxyType({}), MappingProxyType({"error": None})])
@pytest.mark.parametrize("answer", ["answer", "", None])
def test_missing_or_none_error_preserves_success(meta, answer):
    result = execute(meta, answer)
    assert result["answer"] == answer
    assert result["trace"]["model_steps"][0]["response"] == answer
    assert result["latency_s"] is None and result["cost_usd"] is None


@pytest.mark.parametrize("meta", [{"error": None}, {"error": "failure"}])
def test_error_does_not_relax_callback_answer_type(meta):
    with pytest.raises(ValueError, match="callback answer"):
        execute(meta, answer=123)
