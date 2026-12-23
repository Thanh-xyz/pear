"""Synthetic, offline request-local router accounting regressions."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from proxy import ProxyPipeline, RequestStore
from src.routers.llm_router import LLMRouter


def reply(text='{"difficulty": 1, "reason": "synthetic"}', **overrides):
    return {"text": text, "error": None, "input_tokens": 11, "output_tokens": 3,
            "thinking_tokens": 2, "cost_usd": 0.02, "latency_s": 999, **overrides}


def factory(response):
    return lambda tier: SimpleNamespace(generate=lambda prompt: response)


@pytest.mark.parametrize("mode", ["full", "hint"])
def test_routing_and_all_cascade_calls_count_once_in_sqlite(tmp_path, mode):
    router = LLMRouter(client_factory=factory(reply()))
    solver = Mock(return_value=SimpleNamespace(generate=Mock(return_value=reply("47"))))
    with RequestStore(tmp_path / "requests.db") as store:
        pipeline = ProxyPipeline(router=router, store=store, enable_cache=False,
                                 client_factory=solver, cascade_check=lambda *args: False)
        result = pipeline.answer("12 + 35", mode=mode)
        n = len(result["trace"])
        assert n >= 3
        assert result["cost_usd"] == pytest.approx((n + 1) * 0.02)
        assert result["tokens_in"] == (n + 1) * 11
        assert result["tokens_out"] == (n + 1) * 3
        assert result["thinking_tokens"] == (n + 1) * 2
        assert len(router.telemetry) == 1
        assert store.get_stats()["total_cost_usd"] == result["cost_usd"]
        row = store._db.execute("SELECT tokens_in, tokens_out, thinking_tokens, cost FROM requests").fetchone()
        assert row == (result["tokens_in"], result["tokens_out"], result["thinking_tokens"], result["cost_usd"])
        # The provider's synthetic latency is not added to measured wall-clock.
        assert result["latency_ms"] < 999000
        assert result["router_ms"] <= result["latency_ms"]


@pytest.mark.parametrize("override,unknown", [
    ({"cost_usd": None}, ["cost_usd"]),
    ({"input_tokens": None}, ["tokens_in"]),
    ({"extra": {"usage_missing": True}}, ["cost_usd", "tokens_in", "tokens_out", "thinking_tokens"]),
    ({"extra": {"prior_attempt_usage_unknown": True}}, ["cost_usd"]),
])
def test_unknown_router_component_propagates(override, unknown):
    router = LLMRouter(client_factory=factory(reply(**override)))
    result = ProxyPipeline(router=router, enable_cache=False,
                           client_factory=factory(reply("47"))).answer("12 + 35")
    for key in unknown:
        assert result[key] is None
    if "tokens_in" not in unknown:
        assert result["tokens_in"] == 22


@pytest.mark.parametrize("response", [reply("bad json"), reply(error="timeout")])
def test_failed_rating_keeps_observed_usage(response):
    router = LLMRouter(client_factory=factory(response))
    result = ProxyPipeline(router=router, enable_cache=False,
                           client_factory=factory(reply("47"))).answer("12 + 35")
    assert result["tier"] == "pro"
    assert result["cost_usd"] == pytest.approx((len(result["trace"]) + 1) * 0.02)
    assert result["tokens_in"] == (len(result["trace"]) + 1) * 11


def test_raised_rating_has_unknown_totals():
    client = Mock()
    client.generate.side_effect = RuntimeError("synthetic")
    router = LLMRouter(client_factory=lambda tier: client)
    result = ProxyPipeline(router=router, enable_cache=False,
                           client_factory=factory(reply("47"))).answer("12 + 35")
    for key in ("cost_usd", "tokens_in", "tokens_out", "thinking_tokens"):
        assert result[key] is None


def test_interleaved_requests_do_not_read_shared_history():
    a_entered, b_done = Event(), Event()

    def generate(prompt):
        if prompt.endswith("request A"):
            a_entered.set()
            assert b_done.wait(5)
            return reply(cost_usd=0.11, input_tokens=101)
        assert a_entered.wait(5)
        return reply(cost_usd=0.22, input_tokens=202)

    router = LLMRouter(client_factory=lambda tier: SimpleNamespace(generate=generate))
    # Poison cumulative telemetry to prove it is not an accounting source.
    router.telemetry.append({"cost_usd": 999, "input_tokens": 999})
    pipeline = ProxyPipeline(router=router, enable_cache=False,
                             client_factory=factory(reply("47")))

    def answer_b():
        try:
            return pipeline.answer("request B")
        finally:
            b_done.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(pipeline.answer, "request A")
        b = pool.submit(answer_b)
        ra, rb = a.result(timeout=10), b.result(timeout=10)
    assert ra["cost_usd"] == pytest.approx(0.13)
    assert rb["cost_usd"] == pytest.approx(0.24)
    assert (ra["tokens_in"], rb["tokens_in"]) == (112, 213)


def test_cache_and_force_do_not_charge_router():
    router_client = Mock(generate=Mock(return_value=reply()))
    router = LLMRouter(client_factory=lambda tier: router_client)
    pipeline = ProxyPipeline(router=router, client_factory=factory(reply("47")))
    first = pipeline.answer("12 + 35", embedding=[1.0, 0.0])
    cached = pipeline.answer("12 + 35", embedding=[1.0, 0.0])
    forced = pipeline.answer("12 + 35", force_tier="local")
    assert first["cost_usd"] == pytest.approx(0.04)
    assert cached["cached"] and cached["cost_usd"] == 0
    assert cached["tokens_in"] == 0
    assert forced["cost_usd"] == 0.02 and forced["tokens_in"] == 11
    assert forced["router_ms"] == 0
    router_client.generate.assert_called_once()


def test_optional_api_legacy_and_observation_ownership():
    router = LLMRouter(client_factory=factory(reply()))
    assert router.route(["A"], 0.5) == [0]
    indices, calls = router.route_with_telemetry(["B", "C"], 0.5)
    assert indices == [0, 0] and len(calls) == 2
    calls[0]["cost_usd"] = 100
    assert router.telemetry[1]["cost_usd"] == 0.02
    assert router.route_with_telemetry([], 0.5) == ([], [])
    legacy = SimpleNamespace(route=lambda questions, threshold: [0])
    result = ProxyPipeline(router=legacy, enable_cache=False,
                           client_factory=factory(reply("47"))).answer("12 + 35")
    assert result["cost_usd"] == 0.02 and result["tokens_in"] == 11
