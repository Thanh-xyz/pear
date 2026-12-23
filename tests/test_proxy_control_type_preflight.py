"""Python control preflight is offline and precedes all request side effects."""
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from proxy.pipeline import ProxyPipeline
from src.cache import SemanticCache
from src.chains import chain


QUESTION = "Synthetic question 21"
BAD_TYPES = [
    pytest.param([], id="list"),
    pytest.param({}, id="dict"),
    pytest.param(set(), id="set"),
    pytest.param(("full", "local"), id="tuple"),
    pytest.param(np.array(["full", "hint"]), id="ndarray-many"),
    pytest.param(np.array(["local", "flash"]), id="ndarray-tiers"),
    pytest.param(np.array("full"), id="ndarray-scalar"),
    pytest.param(1, id="int"),
    pytest.param(True, id="bool"),
    pytest.param(1.5, id="float"),
    pytest.param(b"full", id="bytes"),
    pytest.param(object(), id="object"),
]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Network/default client forbidden")

    for name in ("connect", "connect_ex", "bind", "listen", "sendto"):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ("getaddrinfo", "create_connection"):
        monkeypatch.setattr(socket, name, denied)
    monkeypatch.setattr(chain, "_default_client_factory", denied)


def make_pipeline(monkeypatch):
    router = SimpleNamespace(route=Mock(return_value=[0]))
    client = SimpleNamespace(generate=Mock(return_value={
        "text": "Synthetic generated answer", "error": None,
    }))
    factory = Mock(return_value=client)
    store = SimpleNamespace(log_request=Mock())
    encoder = Mock(return_value=np.array([1.0, 0.0]))
    pipeline = ProxyPipeline(
        router=router, store=store, client_factory=factory,
        cache=SemanticCache(encoder=encoder), pro_chain_config="C3-mix",
    )
    run_chain = Mock(return_value=SimpleNamespace(
        config="C3-mix", final_text="Synthetic chain answer", traces=[],
    ))
    monkeypatch.setattr(chain, "run_chain", run_chain)
    return pipeline, router, client, factory, store, encoder, run_chain


def counters(pipeline):
    return {
        mode: (len(cache), cache.hits, cache.misses, cache.number_mismatch_rejections)
        for mode, cache in pipeline._caches.items()
    }


@pytest.mark.parametrize("seeded", [False, True])
@pytest.mark.parametrize("field", ["mode", "force_tier"])
@pytest.mark.parametrize("bad", BAD_TYPES + ["", "auto", "FULL", " local ", "bogus"])
def test_invalid_controls_have_no_side_effects(monkeypatch, seeded, field, bad):
    pipeline, router, client, factory, store, encoder, run_chain = make_pipeline(monkeypatch)
    if seeded:
        for mode, cache in pipeline._caches.items():
            cache.put(QUESTION, f"Seeded {mode}", "flash")
    encoder.reset_mock()
    for cache in pipeline._caches.values():
        cache.get = Mock(wraps=cache.get)
        cache.put = Mock(wraps=cache.put)
    before = counters(pipeline)
    # A valid companion field cannot mask the invalid control.
    options = {"mode": "hint", "force_tier": "pro", field: bad}
    with pytest.raises(ValueError, match=f"^{field} must be"):
        pipeline.answer(QUESTION, **options)
    assert counters(pipeline) == before
    for cache in pipeline._caches.values():
        cache.get.assert_not_called()
        cache.put.assert_not_called()
    for spy in (router.route, client.generate, factory, store.log_request, encoder, run_chain):
        spy.assert_not_called()


def test_none_mode_is_not_default(monkeypatch):
    pipeline, router, client, factory, store, encoder, run_chain = make_pipeline(monkeypatch)
    with pytest.raises(ValueError, match="^mode must be"):
        pipeline.answer(QUESTION, mode=None)
    for spy in (router.route, client.generate, factory, store.log_request, encoder, run_chain):
        spy.assert_not_called()


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("tier", [None, "local", "flash", "pro"])
def test_valid_combinations_preserve_routing_and_cache(monkeypatch, mode, tier):
    pipeline, router, client, factory, store, encoder, run_chain = make_pipeline(monkeypatch)
    cache = pipeline._caches[mode]
    cache.put(QUESTION, "Seeded answer", "flash")
    cache.get = Mock(wraps=cache.get)
    before = counters(pipeline)
    result = pipeline.answer(QUESTION, mode=mode, force_tier=tier)
    assert result["mode"] == mode
    assert result["cached"] is (tier is None)
    assert result["tier"] == (tier or "flash")
    router.route.assert_not_called()
    store.log_request.assert_called_once()
    if tier is None:
        cache.get.assert_called_once()
        assert result["answer"] == "Seeded answer"
        factory.assert_not_called()
        run_chain.assert_not_called()
        assert cache.hits == before[mode][1] + 1
    else:
        cache.get.assert_not_called()
        assert cache.hits == before[mode][1]
        assert cache.misses == before[mode][2]
        assert result["route_reason"] == f"forced:{tier}"
        if tier == "pro":
            run_chain.assert_called_once()
            factory.assert_not_called()
        else:
            factory.assert_called_once_with(tier)
            client.generate.assert_called_once()
            run_chain.assert_not_called()


def test_auto_misses_and_hits_keep_mode_namespaces_separate(monkeypatch):
    pipeline, router, client, factory, store, encoder, run_chain = make_pipeline(monkeypatch)
    for mode in ("full", "hint"):
        client.generate.return_value = {"text": f"Generated {mode}", "error": None}
        result = pipeline.answer(QUESTION, mode=mode)
        assert result["cached"] is False
        assert result["tier"] == "local"
        assert result["answer"] == f"Generated {mode}"
    assert router.route.call_count == factory.call_count == 2
    for mode in ("full", "hint"):
        result = pipeline.answer(QUESTION, mode=mode, force_tier=None)
        assert result["cached"] is True
        assert result["answer"] == f"Generated {mode}"
        assert pipeline._caches[mode].hits == pipeline._caches[mode].misses == 1
    assert router.route.call_count == factory.call_count == 2
    assert store.log_request.call_count == 4
    run_chain.assert_not_called()
