"""Exact token accounting across the router/diagnostics boundary, offline only."""
from copy import deepcopy
from fractions import Fraction
import socket
from unittest.mock import Mock

import numpy as np
import pytest

from eval.llm_router_diagnostics import summarize_llm_router_observations
from src.routers.llm_router import LLMRouter


HUGE = 10**1000
TOKEN_KEYS = ("input_tokens", "output_tokens", "thinking_tokens")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", forbidden)


def record(identity="one", **measurements):
    return {"id": identity, "source": "fixture", "split": "synthetic",
            "chosen_tier": 1,
            "observation": {"router_tier": "local", "difficulty": 3,
                            "parse_error": False, "error": None, **measurements}}


@pytest.mark.parametrize("field", TOKEN_KEYS)
@pytest.mark.parametrize("value", [HUGE, 2**53 + 1, np.int64(2**63 - 1)],
                         ids=["outside-float-range", "outside-float-precision", "numpy-int"])
def test_exact_integer_measurement_and_sum(field, value):
    rows = [record("one", **{field: value}), record("two", **{field: value + 0})]
    original = deepcopy(rows)
    result = summarize_llm_router_observations(rows).iloc[0]
    for suffix in ("known_subtotal", "strict_total"):
        assert type(result[f"{field}_{suffix}"]) is int
        assert result[f"{field}_{suffix}"] == 2 * int(value)
    assert rows == original


@pytest.mark.parametrize("field", TOKEN_KEYS)
def test_partial_and_missing_tokens_remain_unknown(field):
    rows = [record("one", **{field: HUGE}), record("two", **{field: None}), record("three")]
    result = summarize_llm_router_observations(rows).iloc[0]
    assert result[f"{field}_known_subtotal"] == HUGE
    assert type(result[f"{field}_known_subtotal"]) is int
    assert result[f"{field}_strict_total"] is None
    assert result[f"{field}_known_count"] == 1
    assert result[f"{field}_unknown_count"] == 2
    assert result[f"{field}_coverage"] == 1 / 3
    missing = summarize_llm_router_observations([record()]).iloc[0]
    assert missing[f"{field}_known_subtotal"] is missing[f"{field}_strict_total"] is None
    assert missing[f"{field}_coverage"] == 0


@pytest.mark.parametrize("field", TOKEN_KEYS)
@pytest.mark.parametrize("bad", [True, np.bool_(False), -HUGE, -1, 1.0, "1"],
                         ids=["bool", "numpy-bool", "negative-huge", "negative", "float", "string"])
def test_token_rejections_unchanged(field, bad):
    with pytest.raises(ValueError, match=field):
        summarize_llm_router_observations([record(**{field: bad})])


@pytest.mark.parametrize("field", ["cost_usd", "latency_s"])
@pytest.mark.parametrize("bad", [HUGE, Fraction(HUGE, 3)], ids=["int", "rational"])
def test_unrepresentable_float_metric_has_controlled_error(field, bad):
    with pytest.raises(ValueError, match=field):
        summarize_llm_router_observations([record(**{field: bad})])


def test_nonfinite_cost_sum_still_rejected():
    with pytest.raises(ValueError, match="Non-finite aggregate: cost_usd"):
        summarize_llm_router_observations([
            record("one", cost_usd=1e308), record("two", cost_usd=1e308)])


def test_fixture_client_to_diagnostics_preserves_routing_and_unknowns():
    responses = [
        {"text": '{"difficulty": 3}', "cost_usd": 0.25, "latency_s": 0.5,
         **dict.fromkeys(TOKEN_KEYS, HUGE)},
        {"text": "broken", "cost_usd": HUGE, "latency_s": HUGE,
         **dict.fromkeys(TOKEN_KEYS, HUGE + 1)},
        {"text": '{"difficulty": 1}', "cost_usd": 0.25,
         "extra": {"usage_missing": True}, **dict.fromkeys(TOKEN_KEYS, HUGE)},
    ]
    questions = ["synthetic valid", "synthetic fallback", "synthetic missing usage"]
    original_responses, original_questions = deepcopy(responses), list(questions)
    client = Mock()
    client.generate.side_effect = responses
    router = LLMRouter(router_tier="local", client_factory=lambda tier: client, examples=())
    tiers, observations = router.route_with_telemetry(questions, threshold=0.5)
    assert tiers == [1, 2, 0]
    rows = [{**record(str(i)), "chosen_tier": chosen, "observation": observation}
            for i, (chosen, observation) in enumerate(zip(tiers, observations, strict=True))]
    original_rows, original_history = deepcopy(rows), deepcopy(router.telemetry)
    result = summarize_llm_router_observations(rows).iloc[0]
    assert client.generate.call_count == 3
    assert rows == original_rows and router.telemetry == original_history
    assert responses == original_responses and questions == original_questions
    assert result.n_valid_rating == 2 and result.n_parse_error == result.n_fallback == 1
    assert result.n_client_error == 0
    for field in TOKEN_KEYS:
        assert result[f"{field}_known_subtotal"] == 2 * HUGE + 1
        assert type(result[f"{field}_known_subtotal"]) is int
        assert result[f"{field}_strict_total"] is None
        assert result[f"{field}_coverage"] == 2 / 3
    assert result.cost_usd_known_subtotal == 0.25
    assert result.cost_usd_strict_total is None and result.cost_usd_unknown_count == 2
    assert result.latency_s_p50 == result.latency_s_p95 == 0.5
    assert result.latency_s_coverage == 1 / 3
