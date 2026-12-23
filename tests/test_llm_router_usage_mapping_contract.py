"""Offline extra-mapping parity through routing and router overhead accounting."""
from collections import UserDict
from types import MappingProxyType, SimpleNamespace
import socket
from unittest.mock import Mock

import pytest

from src.routers.llm_router import LLMRouter


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", forbidden)


def response(extra, *, zero=False):
    return {
        "text": '{"difficulty": 3, "reason": "offline"}',
        "input_tokens": 0 if zero else 11,
        "output_tokens": 0 if zero else 5,
        "thinking_tokens": 0 if zero else 2,
        "cost_usd": 0.0 if zero else 0.125,
        "latency_s": 0.0 if zero else 0.5,
        "extra": extra,
    }


def run(extra, *, zero=False, envelope=dict):
    payload = response(extra, zero=zero)
    client = Mock()
    client.generate.return_value = envelope(payload)
    router = LLMRouter(client_factory=lambda tier: client, examples=())
    tiers, observations = router.route_with_telemetry(["synthetic question"], 0.5)
    client.generate.assert_called_once()
    return tiers, observations, router.telemetry_summary()


FLAGS = [
    {}, {"usage_missing": True}, {"prior_attempt_usage_unknown": True},
    {"usage_missing": True, "prior_attempt_usage_unknown": True},
    {"usage_missing": False, "prior_attempt_usage_unknown": False},
    {"usage_missing": False, "prior_attempt_usage_unknown": True},
]


@pytest.mark.parametrize("mapping", [dict, MappingProxyType, UserDict])
@pytest.mark.parametrize("flags", FLAGS)
@pytest.mark.parametrize("zero", [False, True])
@pytest.mark.parametrize("envelope", [dict, lambda d: SimpleNamespace(**d)],
                         ids=["mapping-response", "object-response"])
def test_extra_mapping_parity_and_public_schema(mapping, flags, zero, envelope):
    extra = mapping(dict(flags))
    actual = run(extra, zero=zero, envelope=envelope)
    assert actual == run(dict(flags), zero=zero, envelope=envelope)
    assert dict(extra) == flags  # Do not mutate caller-owned mappings.
    tiers, observations, summary = actual
    assert tiers == [1]
    usage_missing = flags.get("usage_missing", False)
    unknown_cost = usage_missing or flags.get("prior_attempt_usage_unknown", False)
    payload = response(extra, zero=zero)
    assert observations == [{
        "router_tier": "flash", "difficulty": 3, "reason": "offline",
        "parse_error": False, "error": None,
        **{key: None if usage_missing else payload[key]
           for key in ("input_tokens", "output_tokens", "thinking_tokens")},
        "cost_usd": None if unknown_cost else payload["cost_usd"],
        "latency_s": payload["latency_s"],
    }]
    assert summary == {
        "n_calls": 1, "n_parse_errors": 0, "n_client_errors": 0,
        "total_router_cost_usd": None if unknown_cost else payload["cost_usd"],
        "known_router_cost_usd": None if unknown_cost else payload["cost_usd"],
        "unknown_cost_calls": int(unknown_cost),
        "mean_router_latency_s": payload["latency_s"],
        "p50_router_latency_s": payload["latency_s"],
        "p95_router_latency_s": payload["latency_s"],
        "difficulty_counts": {3: 1},
    }


@pytest.mark.parametrize("extra", [None, [], "usage_missing", 42,
                                  SimpleNamespace(usage_missing=True)])
def test_non_mapping_extra_is_safely_ignored(extra):
    assert run(extra, zero=True) == run({}, zero=True)


@pytest.mark.parametrize("mapping", [dict, MappingProxyType, UserDict])
def test_mixed_history_preserves_known_subtotal_and_unknown_strict_total(mapping):
    client = Mock()
    client.generate.side_effect = [
        response(mapping({"usage_missing": False}), zero=True),
        response(mapping({"usage_missing": True})),
        response(mapping({"prior_attempt_usage_unknown": True})),
        response(mapping({})),
    ]
    router = LLMRouter(client_factory=lambda tier: client, examples=())
    tiers, observations = router.route_with_telemetry(["synthetic"] * 4, 0.5)
    assert tiers == [1] * 4
    assert [row["input_tokens"] for row in observations] == [0, None, 11, 11]
    assert [row["cost_usd"] for row in observations] == [0.0, None, None, 0.125]
    summary = router.telemetry_summary()
    assert summary["n_calls"] == 4
    assert summary["unknown_cost_calls"] == 2
    assert summary["known_router_cost_usd"] == 0.125
    assert summary["total_router_cost_usd"] is None
    assert summary["difficulty_counts"] == {3: 4}
    assert summary["mean_router_latency_s"] == 0.375
    assert summary["p50_router_latency_s"] == summary["p95_router_latency_s"] == 0.5
    assert router.telemetry == observations
