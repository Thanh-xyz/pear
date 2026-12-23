"""Top-level marker contract only; synthetic offline, not real-val evidence."""
from collections import UserDict
from types import SimpleNamespace
import socket
from unittest.mock import Mock

import numpy as np
import pytest

from src.routers.llm_router import LLMRouter


SENTINEL = "PRIVATE_CREDENTIAL_SENTINEL_DO_NOT_EXPORT"
ABSENT = object()


class NoTruthMapping(UserDict):
    def __bool__(self):
        raise AssertionError("Do not inspect Mapping truthiness")


class Hostile:
    def __bool__(self):
        raise AssertionError("Do not coerce marker")

    def __str__(self):
        raise AssertionError("Do not stringify marker")

    def __repr__(self):
        raise AssertionError("Do not represent marker")


class BrokenLengthMapping(NoTruthMapping):
    def __len__(self):
        raise ValueError(SENTINEL)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", forbidden)


def payload(marker=ABSENT, flags=None):
    result = dict(text='{"difficulty": 1, "reason": "offline"}',
                  input_tokens=11, output_tokens=5, thinking_tokens=2,
                  cost_usd=0.125, latency_s=0.5,
                  extra=NoTruthMapping(flags or {}))
    if marker is not ABSENT:
        result["error"] = marker
    return result


@pytest.mark.parametrize("wrap", [dict, lambda d: SimpleNamespace(**d)],
                         ids=["mapping", "object"])
@pytest.mark.parametrize("api", ["route", "route_with_telemetry", "predict_proba"])
@pytest.mark.parametrize("flags", [{}, {"usage_missing": True},
                                   {"prior_attempt_usage_unknown": True}])
@pytest.mark.parametrize("factory,is_error", [
    (lambda: ABSENT, False), (lambda: None, False), (lambda: "", False),
    (lambda: False, False), (dict, False), (list, False), (tuple, False),
    (set, False), (frozenset, False), (lambda: b"", False),
    (lambda: NoTruthMapping({}), False),
    (lambda: True, True), (lambda: SENTINEL, True),
    (lambda: {"message": SENTINEL}, True),
    (lambda: NoTruthMapping({"message": SENTINEL}), True),
    (lambda: [SENTINEL], True), (lambda: (SENTINEL,), True),
    (lambda: {SENTINEL}, True), (lambda: b"error", True),
    (lambda: np.array([1, 2]), True), (Hostile, True),
    (lambda: 0, True), (lambda: 1, True), (lambda: 0.0, True),
    (lambda: BrokenLengthMapping({"message": SENTINEL}), True),
], ids=lambda value: None if isinstance(value, bool) else "marker")
def test_top_marker_boundary(wrap, api, flags, factory, is_error):
    client = Mock()
    client.generate.return_value = wrap(payload(factory(), flags))
    router = LLMRouter(client_factory=lambda tier: client, examples=())
    if api == "predict_proba":
        probabilities = router.predict_proba(["synthetic"])
        assert probabilities.shape == (1, 3)
        if is_error:
            assert probabilities.tolist() == [[0.0, 0.0, 1.0]]
    elif api == "route":
        assert router.route(["synthetic"], 0.0) == [2 if is_error else 0]
    else:
        tiers, rows = router.route_with_telemetry(["synthetic"], 0.0)
        assert tiers == [2 if is_error else 0]
        assert rows == router.telemetry
    row, = router.telemetry
    assert row["error"] == ("client_error" if is_error else None)
    assert row["difficulty"] == (None if is_error else 1)
    assert row["reason"] == (None if is_error else "offline")
    assert row["parse_error"] is False
    missing = flags.get("usage_missing", False)
    unknown = missing or flags.get("prior_attempt_usage_unknown", False)
    for key, value in (("input_tokens", 11), ("output_tokens", 5), ("thinking_tokens", 2)):
        assert row[key] == (None if missing else value)
    assert row["cost_usd"] == (None if unknown else 0.125)
    assert row["latency_s"] == 0.5
    summary = router.telemetry_summary()
    assert summary["n_client_errors"] == int(is_error)
    assert summary["n_parse_errors"] == 0
    assert summary["unknown_cost_calls"] == int(unknown)
    assert SENTINEL not in repr((row, summary))
    client.generate.assert_called_once()


def test_batch_order_and_accounting_survive_bad_markers():
    client = Mock()
    client.generate.side_effect = [payload(), payload(NoTruthMapping({"x": SENTINEL})),
        payload(""), payload(Hostile(), {"usage_missing": True}),
        payload(False), payload(np.array([1, 2]), {"prior_attempt_usage_unknown": True}),
        payload()]
    router = LLMRouter(client_factory=lambda tier: client, examples=())
    tiers, rows = router.route_with_telemetry(["synthetic"] * 7, 0.0)
    assert tiers == [0, 2, 0, 2, 0, 2, 0]
    assert len(rows) == len(router.telemetry) == client.generate.call_count == 7
    assert [r["difficulty"] for r in rows] == [1, None, 1, None, 1, None, 1]
    summary = router.telemetry_summary()
    assert summary["n_calls"] == 7
    assert summary["n_client_errors"] == 3
    assert summary["n_parse_errors"] == 0
    assert summary["known_router_cost_usd"] == 0.625
    assert summary["total_router_cost_usd"] is None
    assert summary["unknown_cost_calls"] == 2
    assert summary["difficulty_counts"] == {1: 4}
    assert SENTINEL not in repr((rows, summary))
