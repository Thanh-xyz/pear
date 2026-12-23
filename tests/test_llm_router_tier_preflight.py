"""AP492: strict router-tier preflight with synthetic, offline dispatch."""
import json
import socket
from unittest.mock import Mock, call

import numpy as np
import pytest

from src.routers.llm_router import LLMRouter, build_difficulty_prompt


class AmbiguousTier:
    def __eq__(self, other):
        pytest.fail("Invalid tier equality must not run")

    def __bool__(self):
        pytest.fail("Invalid tier truthiness must not run")

    def __str__(self):
        pytest.fail("Invalid tier must not be coerced")


class AmbiguousString(str):
    def __eq__(self, other):
        pytest.fail("Overridden string equality must not run")


class FalseyFactory:
    def __init__(self, client):
        self.dispatch = Mock(return_value=client)
        self.truthiness = Mock(return_value=False)

    def __bool__(self):
        return self.truthiness()

    def __call__(self, tier):
        return self.dispatch(tier)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Network/default client must not be used")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    default = Mock(side_effect=forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", default)
    return default


@pytest.mark.parametrize("invalid", [
    None, False, True, 0, 1, "", "FLASH", "reference", " flash ",
    [], ["flash"], {}, {"tier": "flash"}, ("flash",), {"flash"},
    np.array(["flash", "pro"]), np.array(["flash"]), np.array("flash"),
    AmbiguousTier(), AmbiguousString("flash"),
], ids=[
    "none", "false", "true", "zero", "one", "empty-string", "uppercase",
    "unknown", "whitespace", "empty-list", "list", "empty-dict", "dict",
    "tuple", "set", "multi-array", "single-array", "scalar-array",
    "equality-object", "equality-string-subclass",
])
@pytest.mark.parametrize("use_default", [False, True], ids=["injected", "default"])
def test_invalid_tier_fails_before_factory_or_generate(invalid, use_default, offline):
    client = Mock()
    factory = FalseyFactory(client)
    kwargs = {} if use_default else {"client_factory": factory}
    with pytest.raises(ValueError) as exc:
        LLMRouter(router_tier=invalid, examples=(), **kwargs)
    assert str(exc.value) == "router_tier must be local, flash or pro"
    factory.dispatch.assert_not_called()
    factory.truthiness.assert_not_called()
    client.generate.assert_not_called()
    offline.assert_not_called()


@pytest.mark.parametrize("tier", ["local", "flash", "pro"])
def test_valid_tiers_preserve_falsey_factory_routing_and_telemetry(tier, offline):
    client = Mock()
    client.generate.side_effect = [
        {"text": json.dumps({"difficulty": difficulty, "reason": "synthetic"}),
         "input_tokens": 11, "output_tokens": 7, "thinking_tokens": 2,
         "cost_usd": 0.125, "latency_s": 0.25}
        for difficulty in range(1, 6)
    ]
    factory = FalseyFactory(client)
    router = LLMRouter(router_tier=tier, client_factory=factory, examples=())
    assert router.client_factory is factory
    assert router.router_tier == tier
    assert router.telemetry == []
    factory.dispatch.assert_not_called()
    client.generate.assert_not_called()
    questions = [f"synthetic-{difficulty}" for difficulty in range(1, 6)]
    tiers, observations = router.route_with_telemetry(questions, 0.5)
    assert tiers == [0, 0, 1, 2, 2]
    assert observations == [
        {"router_tier": tier, "difficulty": difficulty, "reason": "synthetic",
         "parse_error": False, "input_tokens": 11, "output_tokens": 7,
         "thinking_tokens": 2, "cost_usd": 0.125, "latency_s": 0.25,
         "error": None}
        for difficulty in range(1, 6)
    ]
    assert router.telemetry == observations
    assert factory.dispatch.call_args_list == [call(tier)] * 5
    assert client.generate.call_args_list == [
        call(build_difficulty_prompt(question, examples=())) for question in questions
    ]
    factory.truthiness.assert_not_called()
    offline.assert_not_called()
