"""Offline tests for the tutoring pipeline and its SQLite request telemetry."""
from __future__ import annotations

from contextlib import closing
from hashlib import sha256
import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from proxy import ProxyPipeline, RequestStore, question_sha256
from proxy.pipeline import _ProxyClient
from src.cache import SemanticCache


QUESTION = "12 + 35"
ANALYSIS = '{"dang_bai":"phép cộng","kien_thuc":["cộng số"],"ke_hoach":["tính tổng"]}'
SOLUTION = "Đáp án: 47"
VERIFIED = '{"hop_le": true}'
HINT = "Em thử cộng hai chữ số hàng đơn vị trước nhé?"
MIX_STEPS = [("analyze", "flash"), ("solve", "pro"), ("verify", "flash")]


class StubRouter:
    def __init__(self, index):
        self.route = Mock(return_value=[index])


def _reply(text, **overrides):
    return {
        "text": text, "error": None, "latency_s": 0.25,
        "input_tokens": 10, "output_tokens": 4, "thinking_tokens": 1,
        "cost_usd": 0.01, **overrides,
    }


def _clients(*replies):
    # One ordered script across tiers. An unexpected generation exhausts it.
    factory = Mock()
    factory.return_value.generate.side_effect = replies
    return factory


def _log(store, tier, *, cost, latency_ms, cached=False):
    return store.log_request(
        question_hash=question_sha256(QUESTION), tier=tier, cached=cached,
        tokens_in=0 if cached else 10, tokens_out=0 if cached else 4,
        cost=cost, latency_ms=latency_ms, router_ms=0.0 if cached else 0.5,
    )


def test_empty_store_has_no_rates_cost_latency_or_savings(tmp_path):
    with RequestStore(tmp_path / "requests.db") as store:
        stats = store.get_stats(always_pro_cost_per_req=0.10)

    assert stats == {
        "total_requests": 0,
        "tier_counts": {"local": 0, "flash": 0, "pro": 0},
        "tier_percentages": {"local": None, "flash": None, "pro": None},
        "total_cost_usd": None,
        "known_cost_usd": None,
        "unknown_cost_requests": 0,
        "latency_ms_p50": None,
        "latency_ms_p95": None,
        "cache_hits": 0,
        "cache_hit_rate": None,
        "estimated_savings_vs_always_pro_usd": None,
        "estimated_savings_pct": None,
    }


def test_store_mixed_tiers_hits_percentiles_and_savings(tmp_path):
    with RequestStore(tmp_path / "requests.db") as store:
        _log(store, "local", cost=0.0, latency_ms=20)
        _log(store, "flash", cost=0.02, latency_ms=30)
        _log(store, "pro", cost=0.10, latency_ms=40)
        _log(store, "flash", cost=0.0, latency_ms=10, cached=True)
        assert store.get_stats()["estimated_savings_vs_always_pro_usd"] is None
        stats = store.get_stats(always_pro_cost_per_req=0.10)

    assert stats["total_requests"] == 4
    assert stats["tier_counts"] == {"local": 1, "flash": 2, "pro": 1}
    assert stats["tier_percentages"] == {"local": 25.0, "flash": 50.0, "pro": 25.0}
    assert stats["total_cost_usd"] == pytest.approx(0.12)
    assert stats["known_cost_usd"] == pytest.approx(0.12)
    assert stats["unknown_cost_requests"] == 0
    assert stats["latency_ms_p50"] == 25.0
    assert stats["latency_ms_p95"] == pytest.approx(38.5)
    assert stats["cache_hits"] == 1
    assert stats["cache_hit_rate"] == 0.25
    assert stats["estimated_savings_vs_always_pro_usd"] == pytest.approx(0.28)
    assert stats["estimated_savings_pct"] == pytest.approx(70.0)


def test_store_unknown_cost_keeps_only_known_subtotal(tmp_path):
    with RequestStore(tmp_path / "requests.db") as store:
        _log(store, "pro", cost=None, latency_ms=None)
        assert store.get_stats()["known_cost_usd"] is None
        _log(store, "flash", cost=0.02, latency_ms=10)
        _log(store, "flash", cost=0.03, latency_ms=20)
        stats = store.get_stats(always_pro_cost_per_req=0.10)

    assert stats["total_requests"] == 3
    assert stats["unknown_cost_requests"] == 1
    assert stats["known_cost_usd"] == pytest.approx(0.05)
    assert stats["total_cost_usd"] is None
    assert stats["estimated_savings_vs_always_pro_usd"] is None
    assert stats["estimated_savings_pct"] is None
    assert stats["latency_ms_p50"] == 15.0


def test_store_closes_and_persists_across_reopen(tmp_path):
    path = tmp_path / "logs" / "requests.db"
    with RequestStore(path) as store:
        first_id = _log(store, "local", cost=0.0, latency_ms=1)
        before = store.get_stats()

    with pytest.raises(sqlite3.ProgrammingError):
        store.get_stats()
    with RequestStore(path) as reopened:
        assert reopened.get_stats() == before
        assert _log(reopened, "flash", cost=0.03, latency_ms=4) > first_id
        assert reopened.get_stats()["total_requests"] == 2


def test_question_sha256_hashes_original_utf8_including_whitespace():
    question = " Tính 12 + 35?\n"
    assert question_sha256(question) == sha256(question.encode("utf-8")).hexdigest()
    assert question_sha256(question) != question_sha256(question.strip())


@pytest.mark.parametrize("options,field", [
    ({"threshold": -0.01}, "threshold"),
    ({"threshold": 1.01}, "threshold"),
    ({"threshold": float("nan")}, "threshold"),
    ({"threshold": True}, "threshold"),
    ({"threshold": "0.5"}, "threshold"),
    ({"pro_chain_config": "C4"}, "pro_chain_config"),
])
def test_invalid_pipeline_configuration(options, field):
    with pytest.raises(ValueError, match=field):
        ProxyPipeline(client_factory=_clients(), **options)


@pytest.mark.parametrize("question,options,field", [
    (None, {}, "question"),
    (123, {}, "question"),
    ("", {}, "question"),
    (" \t\n", {}, "question"),
    (QUESTION, {"mode": "brief"}, "mode"),
    (QUESTION, {"force_tier": "auto"}, "force_tier"),
    (QUESTION, {"force_tier": 0}, "force_tier"),
])
def test_invalid_request_fails_before_dispatch(question, options, field):
    router = StubRouter(0)
    clients = _clients()
    pipeline = ProxyPipeline(router=router, client_factory=clients)
    with pytest.raises(ValueError, match=field):
        pipeline.answer(question, **options)
    router.route.assert_not_called()
    clients.assert_not_called()


@pytest.mark.parametrize("index", [-1, 3, True, 1.0, "2"])
def test_invalid_router_index_never_dispatches(index):
    clients = _clients()
    pipeline = ProxyPipeline(router=StubRouter(index), client_factory=clients)
    with pytest.raises(ValueError, match="tier index"):
        pipeline.answer(QUESTION)
    clients.assert_not_called()


@pytest.mark.parametrize("index,tier,mode,replies,steps,answer", [
    (0, "local", "full", [SOLUTION], [("solve_cot", "local")], SOLUTION),
    (1, "flash", "full", [SOLUTION], [("solve_cot", "flash")], SOLUTION),
    (1, "flash", "hint", [HINT], [("hint", "flash")], HINT),
    (2, "pro", "full", [ANALYSIS, SOLUTION, VERIFIED], MIX_STEPS, SOLUTION),
    (2, "pro", "hint", [ANALYSIS, SOLUTION, VERIFIED, HINT], MIX_STEPS + [("tutor", "pro")], HINT),
])
def test_routing_and_default_chains(index, tier, mode, replies, steps, answer):
    router = StubRouter(index)
    clients = _clients(*(_reply(text) for text in replies))
    pipeline = ProxyPipeline(router=router, threshold=0.75, client_factory=clients)
    result = pipeline.answer(QUESTION, mode=mode)

    router.route.assert_called_once_with([QUESTION], 0.75)
    assert result["route_reason"] == "router:StubRouter@tau=0.75"
    assert 0 <= result["router_ms"] <= result["latency_ms"]
    assert result["cached"] is False
    assert result["tier"] == tier
    assert result["mode"] == mode
    assert result["answer"] == answer
    assert result["error"] is None
    assert [(s["step"], s["tier"]) for s in result["trace"]] == steps
    assert clients.call_args_list == [call(model) for _, model in steps]
    prompts = [c.args[0] for c in clients.return_value.generate.call_args_list]
    assert all(QUESTION in prompt for prompt in prompts)
    if tier == "pro" and mode == "hint":
        assert "Chế độ hiện tại: hint" in prompts[-1]
        assert SOLUTION in prompts[-1]


@pytest.mark.parametrize("mode", ["hint", "full"])
@pytest.mark.parametrize("verdict,error,loops", [
    ('{"hop_le": false}', "verify_failed", 3),
    ('broken JSON', "verify_unknown", 1),
])
def test_unverified_c3_is_an_error_and_is_not_cached(mode, verdict, error, loops):
    replies = [_reply(ANALYSIS)]
    for _ in range(loops):
        replies.extend([_reply(SOLUTION), _reply(verdict)])
    clients = _clients(*(replies * 2))
    pipeline = ProxyPipeline(router=StubRouter(2), client_factory=clients,
                             pro_chain_config="C3-mix")
    for _ in range(2):
        result = pipeline.answer(QUESTION, mode=mode)
        assert result["cached"] is False
        assert result["error"] == error
        assert result["answer"] != SOLUTION
        assert "Chưa thể tạo hướng dẫn gia sư" in result["answer"]
        assert [s["step"] for s in result["trace"]] == ["analyze"] + ["solve", "verify"] * loops
        assert result["cost_usd"] == pytest.approx(0.01 * (1 + 2 * loops))
        assert result["tokens_in"] == 10 * (1 + 2 * loops)
    assert clients.return_value.generate.call_count == 2 * (1 + 2 * loops)


def test_force_tier_skips_router_and_lookup_even_with_a_warm_cache():
    cache = SemanticCache()
    cache.put(QUESTION, "cached reply", "local")
    router = StubRouter(0)
    clients = _clients(_reply(SOLUTION))
    pipeline = ProxyPipeline(router=router, client_factory=clients, cache=cache)
    result = pipeline.answer(QUESTION, force_tier="flash")

    router.route.assert_not_called()
    assert cache.hits == cache.misses == 0
    clients.assert_called_once_with("flash")
    assert result["tier"] == "flash"
    assert result["route_reason"] == "forced:flash"
    assert result["router_ms"] == 0.0
    assert result["cached"] is False
    assert result["answer"] == SOLUTION


def test_cache_exact_paraphrase_and_changed_number(tmp_path):
    # All queries have cosine similarity 1, even the one with a changed operand.
    cache = SemanticCache(encoder=lambda text: [1.0, 0.0])
    router = StubRouter(1)
    clients = _clients(_reply(SOLUTION), _reply("Đáp án: 48"))
    with RequestStore(tmp_path / "requests.db") as store:
        pipeline = ProxyPipeline(router=router, client_factory=clients, cache=cache, store=store)
        assert pipeline.answer(QUESTION)["cached"] is False
        for question, match in [(QUESTION, "exact"), ("Cộng 12 với 35", "semantic")]:
            hit = pipeline.answer(question)
            assert hit["cached"] is True
            assert hit["tier"] == "flash"
            assert hit["answer"] == SOLUTION
            assert hit["route_reason"] == f"cache_hit:{match}"
            assert hit["trace"] == [{"step": "cache_hit", "match_type": match, "similarity": 1.0}]
            assert hit["router_ms"] == hit["cost_usd"] == 0.0
            assert hit["tokens_in"] == hit["tokens_out"] == hit["thinking_tokens"] == 0

        changed = pipeline.answer("12 + 36")
        stats = store.get_stats()

    assert changed["cached"] is False
    assert changed["answer"] == "Đáp án: 48"
    assert cache.number_mismatch_rejections == 1
    assert router.route.call_args_list == [call([QUESTION], 0.5), call(["12 + 36"], 0.5)]
    assert clients.call_count == 2
    assert stats["total_requests"] == 4
    assert stats["cache_hits"] == 2
    assert stats["total_cost_usd"] == pytest.approx(0.02)


@pytest.mark.parametrize("modes", [("full", "hint"), ("hint", "full")])
def test_cache_isolated_in_both_directions(modes):
    answers = {"full": SOLUTION, "hint": HINT}
    clients = _clients(*(_reply(answers[mode]) for mode in modes))
    router = StubRouter(0)
    pipeline = ProxyPipeline(
        router=router, client_factory=clients, cache=SemanticCache(encoder=lambda text: [1.0]),
    )
    for mode in modes:
        result = pipeline.answer(QUESTION, mode=mode)
        assert result["cached"] is False
        assert result["answer"] == answers[mode]
    for mode in modes:
        hit = pipeline.answer("Tính tổng 12 và 35", mode=mode)
        assert hit["cached"] is True
        assert hit["answer"] == answers[mode]
    assert router.route.call_count == clients.call_count == 2


def test_proxy_client_preserves_known_usage_and_normalizes_provider_flags():
    known = SimpleNamespace(**_reply(SOLUTION, extra={"usage_missing": False}))
    missing = SimpleNamespace(**_reply(
        "partial", error="timeout", extra={"usage_missing": True},
        input_tokens=0, output_tokens=0, thinking_tokens=0, cost_usd=0.0,
    ))
    retry = SimpleNamespace(**_reply(SOLUTION, extra={"prior_attempt_usage_unknown": True}))
    client = Mock()
    client.generate.side_effect = [known, missing, retry]
    proxy = _ProxyClient(client)

    assert proxy.generate("first") is known
    assert proxy.generate("second") == {"text": "partial", "error": "timeout", "latency_s": 0.25}
    assert proxy.generate("third") == {
        "text": SOLUTION, "error": None, "latency_s": 0.25,
        "input_tokens": 10, "output_tokens": 4, "thinking_tokens": 1,
    }
    assert client.generate.call_args_list == [call("first"), call("second"), call("third")]


def _cascade_replies():
    return [
        _reply("local attempt"),
        _reply("flash attempt"),
        _reply(ANALYSIS),
        _reply(SOLUTION, input_tokens=20, output_tokens=6, thinking_tokens=2, cost_usd=0.05),
        _reply(VERIFIED),
    ]


def test_cascade_accumulates_all_steps_once_and_logs_one_request(tmp_path):
    clients = _clients(*_cascade_replies())
    check = Mock(return_value=False)
    path = tmp_path / "requests.db"
    with RequestStore(path) as store:
        pipeline = ProxyPipeline(
            router=StubRouter(0), client_factory=clients, cascade_check=check, store=store,
        )
        result = pipeline.answer(QUESTION)

    assert check.call_args_list == [
        call(QUESTION, "local attempt", "local"), call(QUESTION, "flash attempt", "flash"),
    ]
    assert result["tier"] == "pro"
    assert result["answer"] == SOLUTION
    assert result["route_reason"] == "router:StubRouter@tau=0.5|cascade:local->flash|cascade:flash->pro"
    steps = [("solve_cot", "local"), ("solve_cot", "flash")] + MIX_STEPS
    assert [(s["step"], s["tier"]) for s in result["trace"]] == steps
    assert clients.call_args_list == [call(tier) for _, tier in steps]
    assert result["tokens_in"] == 60
    assert result["tokens_out"] == 22
    assert result["thinking_tokens"] == 6
    assert result["cost_usd"] == pytest.approx(0.09)
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute(
            "SELECT tier, route_reason, tokens_in, tokens_out, thinking_tokens, cost FROM requests"
        ).fetchall()
    assert rows == [("pro", result["route_reason"], 60, 22, 6, pytest.approx(0.09))]


@pytest.mark.parametrize("position", range(5), ids=["local", "flash", "analyze", "solve", "verify"])
@pytest.mark.parametrize("overrides,expected_tokens", [
    pytest.param({"cost_usd": None}, (60, 22, 6), id="unknown-price"),
    pytest.param({"extra": {"usage_missing": True}}, (None, None, None), id="missing-usage"),
    pytest.param({"extra": {"prior_attempt_usage_unknown": True}}, (60, 22, 6), id="unknown-retry"),
])
def test_cascade_preserves_unknown_from_any_step(position, overrides, expected_tokens):
    replies = _cascade_replies()
    replies[position].update(overrides)
    pipeline = ProxyPipeline(
        router=StubRouter(0), client_factory=_clients(*replies), cascade_check=lambda q, a, tier: False,
    )
    result = pipeline.answer(QUESTION)

    assert result["answer"] == SOLUTION
    assert result["error"] is None
    assert len(result["trace"]) == 5
    assert result["trace"][position]["cost_usd"] is None
    assert result["cost_usd"] is None
    assert (result["tokens_in"], result["tokens_out"], result["thinking_tokens"]) == expected_tokens


def test_verify_retry_charges_each_solve_and_verify_once():
    clients = _clients(
        _reply(ANALYSIS), _reply("46"), _reply('{"hop_le": false, "loi": "Sai tổng"}'),
        _reply(SOLUTION), _reply(VERIFIED),
    )
    result = ProxyPipeline(router=StubRouter(2), client_factory=clients).answer(QUESTION)
    assert result["answer"] == SOLUTION
    assert [(s["step"], s["attempt"]) for s in result["trace"]] == [
        ("analyze", 1), ("solve", 1), ("verify", 1), ("solve", 2), ("verify", 2),
    ]
    assert (result["tokens_in"], result["tokens_out"], result["thinking_tokens"]) == (50, 20, 5)
    assert result["cost_usd"] == pytest.approx(0.05)


def test_error_is_logged_and_never_cached_even_with_nonempty_text(tmp_path):
    path = tmp_path / "requests.db"
    clients = _clients(
        _reply("partial answer", error="timeout", extra={"usage_missing": True}),
        _reply(SOLUTION),
    )
    router = StubRouter(0)
    with RequestStore(path) as store:
        pipeline = ProxyPipeline(router=router, client_factory=clients, store=store)
        failed = pipeline.answer(QUESTION)
        recovered = pipeline.answer(QUESTION)
        hit = pipeline.answer(QUESTION)
        stats = store.get_stats()

    assert failed["error"] == failed["trace"][0]["error"] == "timeout"
    assert failed["cached"] is False
    assert failed["cost_usd"] is None
    assert recovered["cached"] is False
    assert recovered["error"] is None
    assert hit["cached"] is True
    assert hit["answer"] == recovered["answer"] == SOLUTION
    assert router.route.call_count == clients.call_count == 2
    assert stats["total_requests"] == 3
    assert stats["unknown_cost_requests"] == 1
    assert stats["total_cost_usd"] is None
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute(
            "SELECT question_hash, error, cached, tokens_in, cost FROM requests ORDER BY id"
        ).fetchall()
    digest = sha256(QUESTION.encode("utf-8")).hexdigest()
    assert rows == [
        (digest, "timeout", 0, None, None),
        (digest, None, 0, 10, 0.01),
        (digest, None, 1, 0, 0.0),
    ]


def test_pipeline_rejects_unsafe_math_cache():
    unsafe_cache = SemanticCache(require_same_numbers=False, encoder=lambda _: [1.0])
    with pytest.raises(ValueError, match="require_same_numbers=True"):
        ProxyPipeline(cache=unsafe_cache)
