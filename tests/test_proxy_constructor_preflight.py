"""Constructor configuration gates: no checkpoint, encoder or API required."""
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from proxy import pipeline as module
from src.chains import chain


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Network/default client forbidden")

    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    monkeypatch.setattr(chain, "_default_client_factory", Mock(side_effect=denied))


class BoolForbiddenCallable:
    def __init__(self):
        self.calls = Mock(return_value=True)

    def __bool__(self):
        raise AssertionError("Do not test callback truthiness")

    def __call__(self, *args):
        return self.calls(*args)


class FalseyCallable(BoolForbiddenCallable):
    def __bool__(self):
        return False


BAD_CONFIGS = [
    ("pro_chain_config", value)
    for value in (None, [], {}, set(), 1, True, b"C2-mix", "", "unknown", np.array(["C0", "C1"]))
] + [
    ("enable_cache", value)
    for value in (None, "true", "false", "", 0, 1, 0.0, [], {}, np.bool_(True))
] + [
    (field, value)
    for field in ("client_factory", "cascade_check")
    for value in (False, True, 0, 1, "callback", [], {}, object())
]


@pytest.mark.parametrize("field,bad", BAD_CONFIGS)
def test_invalid_config_precedes_load_cache_and_dispatch(monkeypatch, field, bad):
    import joblib

    load = Mock(side_effect=AssertionError("No checkpoint loading"))
    cache = Mock(side_effect=AssertionError("No cache construction"))
    monkeypatch.setattr(joblib, "load", load)
    monkeypatch.setattr(module, "SemanticCache", cache)
    factory = BoolForbiddenCallable()
    cascade = BoolForbiddenCallable()
    kwargs = dict(
        router_model_path="nonexistent-offline-checkpoint.joblib",
        client_factory=factory, cascade_check=cascade,
    )
    kwargs[field] = bad
    with pytest.raises(ValueError, match=f"^{field} must be"):
        module.ProxyPipeline(**kwargs)
    for spy in (load, cache, factory.calls, cascade.calls, chain._default_client_factory):
        spy.assert_not_called()


@pytest.fixture
def cache_constructor(monkeypatch):
    cache = Mock(side_effect=lambda **kwargs: SimpleNamespace(
        threshold=0.9, require_same_numbers=True, encoder=None,
    ))
    monkeypatch.setattr(module, "SemanticCache", cache)
    return cache


@pytest.mark.parametrize("callback_type", [BoolForbiddenCallable, FalseyCallable])
@pytest.mark.parametrize("enabled", [False, True])
def test_callable_identity_without_truthiness(cache_constructor, callback_type, enabled):
    factory, cascade = callback_type(), callback_type()
    fake_client = SimpleNamespace(generate=Mock(return_value={"text": "Synthetic answer", "error": None}))
    factory.calls.return_value = fake_client
    pipeline = module.ProxyPipeline(
        client_factory=factory, cascade_check=cascade, enable_cache=enabled,
    )
    assert pipeline.client_factory is factory
    assert pipeline.cascade_check is cascade
    assert pipeline.enable_cache is enabled
    factory.calls.assert_not_called()
    cascade.calls.assert_not_called()
    client = pipeline._client("local")
    assert client.client is fake_client
    factory.calls.assert_called_once_with("local")
    text, tier, reason, steps = pipeline._execute("Synthetic", "full", "local", "forced")
    assert tier == "local"
    assert len(steps) == 1
    cascade.calls.assert_called_once_with("Synthetic", "Synthetic answer", "local")


@pytest.mark.parametrize("config", chain.CHAIN_CONFIGS)
@pytest.mark.parametrize("enabled", [False, True])
def test_valid_configs_preserve_settings(cache_constructor, config, enabled):
    pipeline = module.ProxyPipeline(pro_chain_config=config, enable_cache=enabled)
    assert pipeline.pro_chain_config == config
    assert pipeline.enable_cache is enabled
    assert pipeline.client_factory is chain._default_client_factory
    assert pipeline.cascade_check is None
    assert cache_constructor.call_count == 2
    chain._default_client_factory.assert_not_called()


def test_defaults_and_explicit_none_preserve_behavior(cache_constructor):
    for kwargs in ({}, {"client_factory": None, "cascade_check": None}):
        pipeline = module.ProxyPipeline(**kwargs)
        assert pipeline.pro_chain_config == "C2-mix"
        assert pipeline.enable_cache is True
        assert pipeline.client_factory is chain._default_client_factory
        assert pipeline.cascade_check is None
        assert set(pipeline._caches) == {"full", "hint"}
    chain._default_client_factory.assert_not_called()
