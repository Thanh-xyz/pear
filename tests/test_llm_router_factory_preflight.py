"""AP485: client configuration preflight, synthetic/offline only."""
import socket
from unittest.mock import Mock

import pytest

from src.routers.llm_router import LLMRouter, build_difficulty_prompt


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Network/default client must not be used")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    default = Mock(side_effect=forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", default)
    return default


@pytest.mark.parametrize("invalid", [False, True, 0, 1, 0.0, "", "factory", [], {}, object()])
def test_noncallable_factory_fails_at_constructor_without_dispatch(invalid, offline):
    with pytest.raises(ValueError, match="client_factory"):
        LLMRouter(client_factory=invalid, examples=())
    offline.assert_not_called()


class FalseyFactory:
    def __init__(self, client):
        self.dispatch = Mock(return_value=client)

    def __bool__(self):
        return False

    def __call__(self, tier):
        return self.dispatch(tier)


def test_falsey_callable_preserved_and_used_once(offline):
    client = Mock()
    client.generate.return_value = {"text": '{"difficulty": 3}'}
    factory = FalseyFactory(client)
    router = LLMRouter(client_factory=factory, examples=())
    assert router.client_factory is factory
    factory.dispatch.assert_not_called()
    client.generate.assert_not_called()
    assert router.route(["synthetic"], 0.5) == [1]
    factory.dispatch.assert_called_once_with("flash")
    client.generate.assert_called_once_with(build_difficulty_prompt("synthetic", examples=()))
    offline.assert_not_called()


@pytest.mark.parametrize("explicit_none", [False, True])
def test_none_and_omitted_factory_use_lazy_offline_default(explicit_none, offline):
    offline.side_effect = None
    offline.return_value.generate.return_value = {"text": '{"difficulty": 1}'}
    kwargs = {"client_factory": None} if explicit_none else {}
    router = LLMRouter(examples=(), **kwargs)
    assert router.client_factory is offline
    assert router.telemetry == []
    offline.assert_not_called()
    offline.return_value.generate.assert_not_called()
    assert router.route(["synthetic"], 0.5) == [0]
    offline.assert_called_once_with("flash")
    offline.return_value.generate.assert_called_once()


def test_real_generation_exception_keeps_fallback_and_unknown_telemetry(offline):
    client = Mock()
    client.generate.side_effect = TimeoutError("PRIVATE_SENTINEL")
    factory = Mock(return_value=client)
    router = LLMRouter(client_factory=factory, examples=())
    tiers, rows = router.route_with_telemetry(["synthetic"], 0.0)
    assert tiers == [2]
    assert rows == [{
        "router_tier": "flash", "difficulty": None, "reason": None,
        "parse_error": False, "input_tokens": None, "output_tokens": None,
        "thinking_tokens": None, "cost_usd": None, "latency_s": None,
        "error": "TimeoutError",
    }]
    assert router.telemetry == rows
    summary = router.telemetry_summary()
    assert summary["n_calls"] == summary["n_client_errors"] == 1
    assert summary["n_parse_errors"] == 0
    assert summary["total_router_cost_usd"] is None
    assert summary["unknown_cost_calls"] == 1
    assert "PRIVATE_SENTINEL" not in repr((rows, summary))
    factory.assert_called_once_with("flash")
    client.generate.assert_called_once()
    offline.assert_not_called()
