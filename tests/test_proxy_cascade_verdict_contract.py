"""Offline contract: cascade callbacks must return a built-in bool."""
from unittest.mock import Mock, call

import pytest

from proxy import ProxyPipeline
from src.cache import SemanticCache
from src.routers.base import ConstantRouter


QUESTION = "12 + 35"


def _pipeline(verdicts, start=0, mode="full", error=None):
    factory = Mock()
    factory.return_value.generate.return_value = {
        "text": "unreviewed solution", "error": error,
        "input_tokens": 10, "output_tokens": 4, "thinking_tokens": 0,
        "latency_s": 0.1,
    }
    check = Mock(side_effect=verdicts)
    cache = SemanticCache(require_same_numbers=True)
    store = Mock()
    pipeline = ProxyPipeline(
        router=ConstantRouter(start), client_factory=factory,
        cascade_check=check, cache=cache, store=store,
        pro_chain_config="C1",
    )
    # Observe both namespaces without depending on cache embedding internals.
    for namespace in pipeline._caches.values():
        namespace.put = Mock(wraps=namespace.put)
    return pipeline, factory, check, store


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("start", [0, 1])
@pytest.mark.parametrize("verdict", [
    None, 0, 1, 0.0, 1.0, "KHÔNG", "false", "", [], [False], {}, {"ok": True},
])
def test_invalid_verdict_raises_without_escalation_cache_or_success_log(mode, start, verdict):
    pipeline, factory, check, store = _pipeline([verdict], start, mode)

    with pytest.raises(TypeError, match="cascade_check must return bool"):
        pipeline.answer(QUESTION, mode=mode)

    assert factory.call_args_list == [call("local" if start == 0 else "flash")]
    assert factory.return_value.generate.call_count == 1
    check.assert_called_once_with(QUESTION, "unreviewed solution", "local" if start == 0 else "flash")
    for cache in pipeline._caches.values():
        cache.put.assert_not_called()
    store.log_request.assert_not_called()


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("start", [0, 1])
def test_true_accepts_current_tier(mode, start):
    pipeline, factory, check, store = _pipeline([True], start, mode)
    result = pipeline.answer(QUESTION, mode=mode)
    assert result["tier"] == ("local" if start == 0 else "flash")
    assert result["error"] is None
    assert factory.return_value.generate.call_count == 1
    assert check.call_count == 1
    assert pipeline._caches[mode].put.call_count == 1
    store.log_request.assert_called_once()


def test_false_escalates_local_to_flash_then_true_stops():
    pipeline, factory, check, store = _pipeline([False, True])
    result = pipeline.answer(QUESTION)
    assert factory.call_args_list == [call("local"), call("flash")]
    assert result["tier"] == "flash"
    assert result["route_reason"].endswith("|cascade:local->flash")
    assert check.call_count == 2
    store.log_request.assert_called_once()


@pytest.mark.parametrize("start,verdicts,tiers", [
    (0, [False, False], ["local", "flash", "pro"]),
    (1, [False], ["flash", "pro"]),
])
def test_false_reaches_pro_in_order(start, verdicts, tiers):
    pipeline, factory, check, store = _pipeline(verdicts, start)
    result = pipeline.answer(QUESTION)
    assert factory.call_args_list == [call(tier) for tier in tiers]
    assert result["tier"] == "pro"
    assert result["error"] is None
    assert check.call_count == len(verdicts)
    store.log_request.assert_called_once()


@pytest.mark.parametrize("mode", ["full", "hint"])
def test_invalid_flash_verdict_after_false_does_not_generate_pro(mode):
    pipeline, factory, check, store = _pipeline([False, "false"], mode=mode)
    with pytest.raises(TypeError, match="cascade_check must return bool"):
        pipeline.answer(QUESTION, mode=mode)
    assert factory.call_args_list == [call("local"), call("flash")]
    assert check.call_count == 2
    pipeline._caches[mode].put.assert_not_called()
    store.log_request.assert_not_called()


@pytest.mark.parametrize("start", [0, 1])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_error_response_bypasses_callback_and_is_not_cached(start, mode):
    pipeline, factory, check, store = _pipeline([], start, mode, error="timeout")
    result = pipeline.answer(QUESTION, mode=mode)
    assert result["error"] == "timeout"
    assert factory.return_value.generate.call_count == 1
    check.assert_not_called()
    pipeline._caches[mode].put.assert_not_called()
    assert store.log_request.call_args.kwargs["error"] == "timeout"
