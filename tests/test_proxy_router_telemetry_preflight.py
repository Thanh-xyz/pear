"""Offline router structure checks must precede solver dispatch and writes."""
from collections import UserDict
from types import MappingProxyType, SimpleNamespace
from unittest.mock import Mock

import pytest

from proxy import ProxyPipeline
from src.cache import SemanticCache


QUESTION = "12 + 35"


def make_pipeline(router, monkeypatch, *, reply_cost=0.01):
    events = []
    cache = SemanticCache(require_same_numbers=True, encoder=lambda _: [1.0])
    cache_get = Mock(side_effect=lambda *a, **kw: events.append("cache.get"))
    cache_put = Mock(side_effect=lambda *a, **kw: events.append("cache.put"))
    monkeypatch.setattr(cache, "get", cache_get)
    monkeypatch.setattr(cache, "put", cache_put)
    generate = Mock(side_effect=lambda prompt: (
        events.append("generate") or {
            "text": "47", "error": None, "latency_s": 0.1,
            "input_tokens": 10, "output_tokens": 4, "thinking_tokens": 1,
            "cost_usd": reply_cost,
        }
    ))
    factory = Mock(side_effect=lambda tier: (
        events.append("client_factory") or SimpleNamespace(generate=generate)
    ))
    store = SimpleNamespace(log_request=Mock(
        side_effect=lambda **kw: events.append("store.log_request")
    ))
    pipeline = ProxyPipeline(router=router, cache=cache, store=store, client_factory=factory)
    execute = pipeline._execute
    monkeypatch.setattr(pipeline, "_execute", Mock(side_effect=lambda *args: (
        events.append("_execute") or execute(*args)
    )))
    return pipeline, events, factory, generate, cache_put, store


def telemetry_router(result, events):
    return SimpleNamespace(route_with_telemetry=Mock(
        side_effect=lambda *args: events.append("route") or result
    ))


@pytest.mark.parametrize("result,message", [
    (([0], None), "observations.*list of mappings"),
    (([0], "bad"), "observations.*list of mappings"),
    (([0], {}), "observations.*list of mappings"),
    (([0], ({},)), "observations.*list of mappings"),
    (([0], [7]), "observations.*list of mappings"),
    (([0], [{}, None]), "observations.*list of mappings"),
    (([], []), "exactly one tier index"),
    (([0, 1], []), "exactly one tier index"),
    ((None, []), "exactly one tier index"),
    (([True], []), "tier index"),
    (([False], []), "tier index"),
    (([-1], []), "tier index"),
    (([3], []), "tier index"),
    (([1.0], []), "tier index"),
    ((["0"], []), "tier index"),
    (None, "contract requires.*decisions, observations"),
    (([0],), "contract requires.*decisions, observations"),
    (([0], [], []), "contract requires.*decisions, observations"),
])
def test_invalid_structure_precedes_all_dispatch_and_writes(monkeypatch, result, message):
    pipeline, events, factory, generate, put, store = make_pipeline(SimpleNamespace(), monkeypatch)
    pipeline.router = telemetry_router(result, events)
    with pytest.raises(ValueError, match=message):
        pipeline.answer(QUESTION)
    assert events == ["cache.get", "route"]
    pipeline._execute.assert_not_called()
    factory.assert_not_called()
    generate.assert_not_called()
    put.assert_not_called()
    store.log_request.assert_not_called()


@pytest.mark.parametrize("mapping", [dict, UserDict, MappingProxyType])
@pytest.mark.parametrize("cost,expected", [(0.02, 0.03), (0.0, 0.01), (None, None)])
def test_mapping_observations_preserve_accounting_and_dispatch_order(monkeypatch, mapping, cost, expected):
    pipeline, events, factory, generate, put, store = make_pipeline(SimpleNamespace(), monkeypatch)
    observation = {"input_tokens": 7, "output_tokens": 2, "thinking_tokens": 3}
    if cost is not None:
        observation["cost_usd"] = cost
    pipeline.router = telemetry_router(([0], [mapping(observation)]), events)
    result = pipeline.answer(QUESTION)
    assert events == ["cache.get", "route", "_execute", "client_factory", "generate",
                      "cache.put", "store.log_request"]
    assert (result["tokens_in"], result["tokens_out"], result["thinking_tokens"]) == (17, 6, 4)
    if expected is None:
        assert result["cost_usd"] is None
    else:
        assert result["cost_usd"] == pytest.approx(expected)
    assert store.log_request.call_args.kwargs["cost"] == result["cost_usd"]


def test_true_zero_and_missing_usage_are_not_conflated(monkeypatch):
    pipeline, events, *_ = make_pipeline(SimpleNamespace(), monkeypatch, reply_cost=0.0)
    pipeline.router = telemetry_router(([0], [{"cost_usd": 0.0}]), events)
    result = pipeline.answer(QUESTION)
    assert result["cost_usd"] == 0.0
    assert (result["tokens_in"], result["tokens_out"], result["thinking_tokens"]) == (None, None, None)


@pytest.mark.parametrize("kind", ["empty-observations", "legacy", "forced"])
def test_free_legacy_and_forced_routing_remain_supported(monkeypatch, kind):
    pipeline, events, *_ = make_pipeline(SimpleNamespace(), monkeypatch)
    options = {}
    if kind == "legacy":
        pipeline.router = SimpleNamespace(route=Mock(return_value=[0]))
    elif kind == "forced":
        pipeline.router = telemetry_router(None, events)
        options["force_tier"] = "local"
    else:
        pipeline.router = telemetry_router(([0], []), events)
    result = pipeline.answer(QUESTION, **options)
    assert result["tier"] == "local"
    assert result["cost_usd"] == 0.01
    assert result["tokens_in"] == 10
    if kind == "forced":
        pipeline.router.route_with_telemetry.assert_not_called()
        assert events[0] == "_execute"
