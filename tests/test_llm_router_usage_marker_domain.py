"""Offline usage-marker domain: never coerce provider values to booleans."""
import json
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from src.routers.llm_router import LLMRouter


ABSENT = object()


class NoCoercion:
    def __bool__(self):
        raise AssertionError("marker truthiness invoked")

    def __eq__(self, other):
        raise AssertionError("marker equality invoked")

    def __repr__(self):
        raise AssertionError("marker representation invoked")


MARKERS = [
    ABSENT, None, False, True, "", "false", "private-marker", 0, 1, 0.0,
    float("nan"), [], [1], {}, {"private": 1}, np.array([]),
    np.array([0, 1]), np.bool_(False), NoCoercion(),
]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", forbidden)


def response(extra, difficulty=1, **overrides):
    return dict(
        text=json.dumps({"difficulty": difficulty, "reason": "offline"}),
        input_tokens=11, output_tokens=5, thinking_tokens=2,
        cost_usd=0.125, latency_s=0.5, extra=extra, **overrides,
    )


def assert_usage(row, summary, missing, unknown):
    assert [row[k] for k in ("input_tokens", "output_tokens", "thinking_tokens")] == (
        [None] * 3 if missing else [11, 5, 2]
    )
    assert row["cost_usd"] == (None if unknown else 0.125)
    assert row["latency_s"] == 0.5
    assert summary["unknown_cost_calls"] == int(unknown)
    assert summary["known_router_cost_usd"] == (None if unknown else 0.125)
    assert summary["total_router_cost_usd"] == (None if unknown else 0.125)
    json.dumps([row, summary], allow_nan=False)


@pytest.mark.parametrize("api", ["route", "route_with_telemetry"])
@pytest.mark.parametrize("wrap", [dict, lambda d: SimpleNamespace(**d)])
@pytest.mark.parametrize("difficulty,tier", [(1, 0), (2, 0), (3, 1), (4, 2), (5, 2)])
@pytest.mark.parametrize("key", ["usage_missing", "prior_attempt_usage_unknown"])
@pytest.mark.parametrize("marker", MARKERS, ids=[f"domain-{i}" for i in range(len(MARKERS))])
def test_marker_domain_does_not_change_valid_routing(api, wrap, difficulty, tier, key, marker):
    extra = {} if marker is ABSENT else {key: marker}
    client = Mock()
    client.generate.return_value = wrap(response(extra, difficulty))
    router = LLMRouter(client_factory=lambda tier: client, examples=())
    if api == "route":
        tiers = router.route(["synthetic"], 0.5)
        rows = router.telemetry
    else:
        tiers, rows = router.route_with_telemetry(["synthetic"], 0.5)
    client.generate.assert_called_once()
    assert tiers == [tier]
    row, = rows
    assert row["difficulty"] == difficulty
    assert row["error"] is None and row["parse_error"] is False
    unknown = marker is not ABSENT and marker is not None and marker is not False
    assert_usage(row, router.telemetry_summary(), key == "usage_missing" and unknown, unknown)
    if marker is not ABSENT:
        assert extra[key] is marker


@pytest.mark.parametrize("usage", [None, False, True, NoCoercion()], ids=["none", "false", "true", "invalid"])
@pytest.mark.parametrize("prior", [None, False, True, NoCoercion()], ids=["none", "false", "true", "invalid"])
@pytest.mark.parametrize("error_fields", [{}, {"error": "private-error"}])
def test_both_markers_keep_error_fallback_and_current_usage(usage, prior, error_fields):
    client = Mock()
    client.generate.return_value = response(
        {"usage_missing": usage, "prior_attempt_usage_unknown": prior, **error_fields},
    )
    router = LLMRouter(client_factory=lambda tier: client, examples=())
    tiers, rows = router.route_with_telemetry(["synthetic"], 0.5)
    client.generate.assert_called_once()
    assert tiers == ([2] if error_fields else [0])
    row, = rows
    assert row["error"] == ("client_error" if error_fields else None)
    assert row["parse_error"] is False
    missing = usage is not None and usage is not False
    unknown = missing or (prior is not None and prior is not False)
    assert_usage(row, router.telemetry_summary(), missing, unknown)


def test_unknown_markers_do_not_pollute_known_subtotal_or_trigger_extra_calls():
    client = Mock()
    client.generate.side_effect = [response(extra) for extra in (
        {}, {"usage_missing": []}, {"prior_attempt_usage_unknown": NoCoercion()},
    )]
    router = LLMRouter(client_factory=lambda tier: client, examples=())
    tiers, rows = router.route_with_telemetry(["synthetic"] * 3, 0.5)
    assert tiers == [0, 0, 0]
    assert client.generate.call_count == 3
    assert [row["cost_usd"] for row in rows] == [0.125, None, None]
    summary = router.telemetry_summary()
    assert summary["unknown_cost_calls"] == 2
    assert summary["known_router_cost_usd"] == 0.125
    assert summary["total_router_cost_usd"] is None
    json.dumps([rows, summary], allow_nan=False)
