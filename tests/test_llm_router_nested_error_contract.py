"""Synthetic offline response-error boundary; no validation-set evaluation."""
from collections import UserDict
from types import MappingProxyType, SimpleNamespace
import socket
from unittest.mock import Mock

import pytest

from src.routers.llm_router import LLMRouter


SENTINEL = "PRIVATE_PROVIDER_SENTINEL_DO_NOT_EXPORT"
ABSENT = object()


class NoTruthMapping(UserDict):
    def __bool__(self):
        raise AssertionError("Mapping truthiness is not the error contract")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", forbidden)


def payload(extra=ABSENT):
    result = {
        "text": '{"difficulty": 1, "reason": "offline"}',
        "input_tokens": 11, "output_tokens": 5, "thinking_tokens": 2,
        "cost_usd": 0.125, "latency_s": 0.5,
    }
    if extra is not ABSENT:
        result["extra"] = extra
    return result


def invoke(response, api):
    client = Mock()
    client.generate.return_value = response
    router = LLMRouter(client_factory=lambda tier: client, examples=())
    if api == "route":
        tiers = router.route(["synthetic"], 0.0)
        observations = router.telemetry
    else:
        tiers, observations = router.route_with_telemetry(["synthetic"], 0.0)
    client.generate.assert_called_once()
    return tiers, observations, router.telemetry_summary()


@pytest.mark.parametrize("api", ["route", "route_with_telemetry"])
@pytest.mark.parametrize("wrap", [MappingProxyType, lambda d: SimpleNamespace(**d)],
                         ids=["mapping-response", "object-response"])
@pytest.mark.parametrize("mapping", [dict, MappingProxyType, NoTruthMapping])
@pytest.mark.parametrize("marker", [SENTINEL, {"message": SENTINEL},
                                     NoTruthMapping({"message": SENTINEL})])
@pytest.mark.parametrize("flags", [{}, {"usage_missing": True},
                                   {"prior_attempt_usage_unknown": True}])
def test_nested_error_invalidates_valid_text_without_leaking_or_losing_usage(
    api, wrap, mapping, marker, flags,
):
    extra = mapping({"error": marker, **flags})
    before = dict(extra)
    tiers, rows, summary = invoke(wrap(payload(extra)), api)
    assert tiers == [2]
    row, = rows
    assert row["difficulty"] is row["reason"] is None
    assert row["error"] == "client_error" and row["parse_error"] is False
    assert SENTINEL not in repr((rows, summary))
    missing = flags.get("usage_missing", False)
    unknown = missing or flags.get("prior_attempt_usage_unknown", False)
    assert row["cost_usd"] == (None if unknown else 0.125)
    for key in ("input_tokens", "output_tokens", "thinking_tokens"):
        assert row[key] == (None if missing else payload()[key])
    assert row["latency_s"] == 0.5
    assert summary["n_client_errors"] == 1
    assert summary["n_parse_errors"] == 0
    assert summary["difficulty_counts"] == {}
    assert summary["unknown_cost_calls"] == int(unknown)
    assert summary["known_router_cost_usd"] == (None if unknown else 0.125)
    assert summary["total_router_cost_usd"] == (None if unknown else 0.125)
    assert dict(extra) == before


@pytest.mark.parametrize("api", ["route", "route_with_telemetry"])
@pytest.mark.parametrize("extra", [ABSENT, None, [], SENTINEL,
    SimpleNamespace(error=SENTINEL), NoTruthMapping({}),
    NoTruthMapping({"unrelated": SENTINEL}),
    *[NoTruthMapping({"error": marker}) for marker in
      (None, "", {}, NoTruthMapping({}), False, True, 0, 1, [], [SENTINEL])]])
def test_absent_empty_or_unsupported_nested_markers_preserve_success(api, extra):
    tiers, rows, summary = invoke(payload(extra), api)
    assert tiers == [0]
    assert rows[0]["difficulty"] == 1
    assert rows[0]["error"] is None
    assert not rows[0]["parse_error"]
    assert summary["known_router_cost_usd"] == 0.125


@pytest.mark.parametrize("wrap", [dict, lambda d: SimpleNamespace(**d)])
def test_top_level_error_remains_safe_and_preserves_known_cost(wrap):
    response = payload(NoTruthMapping({}))
    response["error"] = SENTINEL
    tiers, rows, summary = invoke(wrap(response), "route_with_telemetry")
    assert tiers == [2]
    assert rows[0]["error"] == "client_error"
    assert SENTINEL not in repr((rows, summary))
    assert summary["known_router_cost_usd"] == 0.125


def test_mixed_error_history_keeps_known_subtotal_and_unknown_total():
    client = Mock()
    client.generate.side_effect = [payload(NoTruthMapping({"error": SENTINEL, **flags}))
                                  for flags in ({}, {"usage_missing": True},
                                                {"prior_attempt_usage_unknown": True})]
    router = LLMRouter(client_factory=lambda tier: client, examples=())
    tiers, rows = router.route_with_telemetry(["synthetic"] * 3, 0.5)
    assert tiers == [2, 2, 2]
    assert [row["cost_usd"] for row in rows] == [0.125, None, None]
    summary = router.telemetry_summary()
    assert summary["known_router_cost_usd"] == 0.125
    assert summary["total_router_cost_usd"] is None
    assert summary["unknown_cost_calls"] == 2
    assert summary["n_client_errors"] == 3
