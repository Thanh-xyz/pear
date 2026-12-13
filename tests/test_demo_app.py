"""Offline contract tests for the Vietnamese tutor demo and its public API."""
from __future__ import annotations

from collections import Counter
import sys
from threading import Barrier
from unittest.mock import Mock, call

import pytest

import demo
from demo import ProxyDemoClient
from proxy.store import RequestStore


QUESTION = "Tính 48 ÷ 6 + 3 × 5."
ANSWER = "48 ÷ 6 + 3 × 5 = 8 + 15 = 23."


def _completion(content=ANSWER, **fields):
    return {"choices": [{"message": {"role": "assistant", "content": content}}], **fields}


def test_package_exports_demo_api():
    names = {
        "DEMO_QUESTIONS", "ProxyDemoClient", "build_demo", "format_tier_badge",
        "format_metrics_markdown", "format_trace_markdown", "format_stats_markdown",
    }
    assert names <= set(demo.__all__)
    for name in names:
        assert getattr(demo, name) is getattr(demo.app, name)


def test_vietnamese_demo_questions_and_cache_replay():
    items = demo.DEMO_QUESTIONS
    assert len(items) == 10
    assert [item["id"] for item in items] == [f"{i:02d}" for i in range(1, 11)]
    assert Counter(item["difficulty"] for item in items) == {"easy": 3, "medium": 4, "hard": 3}
    for item in items:
        question = item["question"]
        assert isinstance(question, str) and question.strip()
        # Check Vietnamese words rather than non-ASCII math symbols such as ÷ or √.
        assert {"tính", "giải", "một", "tìm", "có", "số"}.intersection(question.casefold().split()), item["id"]
    assert items[9]["question"] == items[0]["question"]


@pytest.mark.parametrize("question", [None, 123, "", "  \n\t"])
def test_ask_rejects_invalid_question_before_transport(question):
    transport = Mock()
    with pytest.raises(ValueError, match="question"):
        ProxyDemoClient(transport=transport).ask(question)
    transport.assert_not_called()


@pytest.mark.parametrize("field, value", [("mode", "solve"), ("mode", None), ("model", "other"), ("model", None)])
def test_ask_rejects_invalid_options_before_transport(field, value):
    transport = Mock()
    with pytest.raises(ValueError, match=field):
        ProxyDemoClient(transport=transport).ask(QUESTION, **{field: value})
    transport.assert_not_called()


def test_ask_default_request_and_first_choice_with_router_metadata():
    usage = {"prompt_tokens": 17, "completion_tokens": 8, "total_tokens": 25}
    trace = [{"step": "cache_hit", "match_type": "exact", "similarity": 1.0}]
    router = {
        "tier": "flash", "route_reason": "cache_hit", "cached": True, "cost_usd": 0.0,
        "latency_ms": 4.25, "router_ms": 0.0, "mode": "full", "trace": trace,
    }
    response = _completion(model="auto", usage=usage, x_router={"requested_model": "auto", **router})
    response["choices"].append({"message": {"content": "Second choice"}})
    transport = Mock(return_value=response)

    result = ProxyDemoClient(transport=transport).ask(QUESTION)

    transport.assert_called_once_with("POST", "/v1/chat/completions", {
        "model": "auto", "mode": "full", "messages": [{"role": "user", "content": QUESTION}],
    })
    assert result == {"answer": ANSWER, "usage": usage, **router}


@pytest.mark.parametrize("model", ["local", "flash", "pro"])
def test_ask_forced_model_and_hint_preserve_missing_telemetry(model):
    transport = Mock(return_value=_completion(model=model))
    result = ProxyDemoClient(transport=transport).ask(QUESTION, mode="hint", model=model)

    transport.assert_called_once_with("POST", "/v1/chat/completions", {
        "model": model, "mode": "hint", "messages": [{"role": "user", "content": QUESTION}],
    })
    assert result == {
        "answer": ANSWER, "tier": model, "mode": "hint", "route_reason": None, "cached": False,
        "usage": {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
        "cost_usd": None, "latency_ms": None, "router_ms": None, "trace": [],
    }


def test_ask_keeps_partial_usage_and_explicit_nulls_separate_from_zero():
    transport = Mock(return_value=_completion(
        usage={"prompt_tokens": 0, "completion_tokens": None},
        x_router={"cost_usd": None, "latency_ms": None, "router_ms": 1.5, "mode": "hint", "trace": None},
    ))
    result = ProxyDemoClient(transport=transport).ask(QUESTION)
    assert result["usage"] == {"prompt_tokens": 0, "completion_tokens": None, "total_tokens": None}
    assert result["cost_usd"] is None and result["latency_ms"] is None
    assert result["router_ms"] == 1.5
    assert result["mode"] == "hint"
    assert result["trace"] == []


@pytest.mark.parametrize("response", [
    {}, {"choices": None}, {"choices": []}, {"choices": [{}]}, {"choices": [{"message": {}}]},
])
def test_ask_rejects_missing_answer(response):
    with pytest.raises(ValueError, match="Missing answer"):
        ProxyDemoClient(transport=Mock(return_value=response)).ask(QUESTION)


@pytest.mark.parametrize("content", [None, "", " \t\n", 23, ["text"]])
def test_ask_rejects_empty_or_non_text_answer(content):
    with pytest.raises(ValueError, match="Empty answer"):
        ProxyDemoClient(transport=Mock(return_value=_completion(content))).ask(QUESTION)


def test_compare_requests_both_models_in_parallel_for_the_same_hint():
    both_started = Barrier(2, timeout=5)

    def respond(method, path, payload):
        both_started.wait()
        return _completion(content=payload["model"])

    transport = Mock(side_effect=respond)
    result = ProxyDemoClient(transport=transport).compare_auto_vs_pro(QUESTION, mode="hint")
    assert transport.call_count == 2
    transport.assert_has_calls([
        call("POST", "/v1/chat/completions", {
            "model": model, "mode": "hint", "messages": [{"role": "user", "content": QUESTION}],
        }) for model in ("auto", "pro")
    ], any_order=True)
    assert result["auto"]["answer"] == "auto"
    assert result["pro"]["answer"] == "pro"


@pytest.mark.parametrize("costs, latencies, saved, pct, diff_ms", [
    ((0.01, 0.04), (120, 305), 0.03, 75, 185),
    ((0.06, 0.04), (305, 120), -0.02, -50, -185),
    ((0, 0.04), (0, 120), 0.04, 100, 120),
    ((0.01, 0), (120, 120), -0.01, None, 0),
    ((None, 0.04), (120, 305), None, None, 185),
    ((0.01, None), (120, 305), None, None, 185),
    ((0.01, 0.04), (None, 305), 0.03, 75, None),
    ((0.01, 0.04), (120, None), 0.03, 75, None),
    ((None, None), (None, None), None, None, None),
])
def test_compare_pro_minus_auto_with_independent_unknowns(costs, latencies, saved, pct, diff_ms):
    def transport(method, path, payload):
        index = {"auto": 0, "pro": 1}[payload["model"]]
        return _completion(x_router={"cost_usd": costs[index], "latency_ms": latencies[index]})

    result = ProxyDemoClient(transport=transport).compare_auto_vs_pro(QUESTION)
    for key, expected in (("cost_saved_usd", saved), ("cost_saved_pct", pct), ("latency_diff_ms", diff_ms)):
        if expected is None:
            assert result[key] is None
        else:
            assert result[key] == pytest.approx(expected)


def test_stats_and_health_get_without_payload():
    stats = {"total_requests": 7, "total_cost_usd": None}
    health = {"status": "ok", "pipeline_configured": True, "store_configured": True}
    transport = Mock(side_effect=[stats, health])
    client = ProxyDemoClient(transport=transport)
    assert client.get_stats() == stats
    assert client.get_health() == health
    assert transport.call_args_list == [call("GET", "/stats", None), call("GET", "/health", None)]


@pytest.mark.parametrize("tier, label", [
    ("local", "Tầng 0 · Local"), ("flash", "Tầng 1 · Flash"), ("pro", "Tầng 2 · Pro"),
    (None, "Tầng chưa rõ (unknown)"), ("unrecognized", "Tầng chưa rõ (unknown)"),
])
@pytest.mark.parametrize("cached", [False, True])
def test_tier_badge(tier, label, cached):
    suffix = " · **Cache hit**" if cached else ""
    assert demo.format_tier_badge(tier, cached=cached) == f"**{label}**{suffix}"


def test_metrics_show_cost_latency_token_breakdown_and_routing():
    result = {
        "cost_usd": 0.00001234, "latency_ms": 123.456, "router_ms": 0,
        "usage": {"prompt_tokens": 17, "completion_tokens": 8, "total_tokens": 25},
        "mode": "hint", "route_reason": "forced:pro",
    }
    assert demo.format_metrics_markdown(result) == (
        "**Chi phí** $0.00001234 · **Độ trễ** 123.46 ms · **Router** 0.00 ms\n\n"
        "**Token** vào 17 · ra 8 · tổng 25\n\n"
        "**Chế độ** hint · **Lý do chọn tầng** forced:pro"
    )


@pytest.mark.parametrize("result", [{}, {
    "cost_usd": None, "latency_ms": None, "router_ms": None,
    "usage": {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
}])
def test_metrics_do_not_impute_missing_values(result):
    markdown = demo.format_metrics_markdown(result)
    assert "**Chi phí** unknown · **Độ trễ** unknown · **Router** unknown" in markdown
    assert "**Token** vào unknown · ra unknown · tổng unknown" in markdown
    assert "$0" not in markdown


@pytest.mark.parametrize("trace", [None, []])
def test_empty_trace(trace):
    assert demo.format_trace_markdown(trace) == "Chưa có dữ liệu về các bước xử lý."


def test_cache_trace_shows_match_and_similarity():
    trace = [{"step": "cache_hit", "match_type": "semantic", "similarity": 0.98765}]
    assert demo.format_trace_markdown(trace) == "1. **cache_hit** · semantic · độ tương đồng 0.988"


@pytest.mark.parametrize("chain", ["C2-mix", "C3-mix"])
def test_chain_trace_shows_only_metadata_and_hides_worked_solution(chain):
    trace = [
        {"step": "analyze", "tier": "flash", "attempt": 1, "text": "Phép tính hỗn hợp",
         "cost_usd": 0.001, "latency_s": 0.025},
        {"step": "solve", "tier": "pro", "attempt": 1, "text": ANSWER,
         "cost_usd": 0.02, "latency_s": 1.5},
        {"step": "verify", "tier": "flash", "attempt": 1, "text": '{"hop_le": true}',
         "cost_usd": 0.005, "latency_s": 0.15},
    ]
    expected = [
        "1. **analyze** · flash · lần 1 · $0.00100000 · 25.00 ms",
        "2. **solve** · pro · lần 1 · $0.02000000 · 1500.00 ms",
        "3. **verify** · flash · lần 1 · $0.00500000 · 150.00 ms",
    ]
    if chain == "C3-mix":
        trace.append({"step": "tutor", "tier": "pro", "attempt": 1, "text": "Em thực hiện phép nào trước?",
                      "cost_usd": None, "latency_s": 0.5})
        expected.append("4. **tutor** · pro · lần 1 · unknown · 500.00 ms")

    markdown = demo.format_trace_markdown(trace)
    assert all(step["text"] not in markdown for step in trace)
    assert markdown.splitlines() == expected


def test_trace_marks_failed_retry_without_exposing_error_details():
    trace = [{"step": "solve", "tier": "pro", "attempt": 2, "error": "timeout",
              "latency_ms": 84.5, "latency_s": 1.0, "cost_usd": None}]
    assert demo.format_trace_markdown(trace) == "1. **solve** · pro · lần 2 · unknown · 84.50 ms · **Lỗi**"


def test_stats_render_request_store_counts_rates_percentiles_and_savings():
    requests = [
        ("local", True, 0), ("flash", False, 0.01), ("flash", False, 0.01),
        ("pro", False, 0.03), ("pro", False, 0.03), ("pro", False, 0.04),
    ]
    with RequestStore(":memory:") as store:
        for index, (tier, cached, cost) in enumerate(requests):
            store.log_request(
                question_hash=str(index), tier=tier, cached=cached, tokens_in=None, tokens_out=None,
                cost=cost, latency_ms=index * 10, router_ms=None,
            )
        stats = store.get_stats(always_pro_cost_per_req=0.05)

    assert demo.format_stats_markdown(stats).splitlines() == [
        "| Chỉ số | Giá trị |",
        "|---|---:|",
        "| Tổng yêu cầu | 6 |",
        "| Tầng 0 · Local | 1 (16.67%) |",
        "| Tầng 1 · Flash | 2 (33.33%) |",
        "| Tầng 2 · Pro | 3 (50.00%) |",
        "| Tổng chi phí | $0.12000000 |",
        "| Chi phí đã biết | $0.12000000 |",
        "| Yêu cầu chưa rõ chi phí | 0 |",
        "| Độ trễ p50 | 25.00 ms |",
        "| Độ trễ p95 | 47.50 ms |",
        "| Cache hit | 1 (16.67%) |",
        "| Ước tính tiết kiệm so với luôn dùng Pro | $0.18000000 (60.00%) |",
    ]


def test_empty_store_distinguishes_zero_counts_from_unknown_rates_and_costs():
    with RequestStore(":memory:") as store:
        markdown = demo.format_stats_markdown(store.get_stats())
    assert "| Tổng yêu cầu | 0 |" in markdown
    assert "| Tầng 0 · Local | 0 (unknown) |" in markdown
    assert "| Cache hit | 0 (unknown) |" in markdown
    assert "| Tổng chi phí | unknown |" in markdown
    assert "| Chi phí đã biết | unknown |" in markdown
    assert "| Độ trễ p50 | unknown |" in markdown
    assert "| Độ trễ p95 | unknown |" in markdown
    assert "| Ước tính tiết kiệm so với luôn dùng Pro | unknown (unknown) |" in markdown
    assert "$0" not in markdown


def test_absent_stats_fields_do_not_default_to_zero():
    markdown = demo.format_stats_markdown({})
    assert "| Tổng yêu cầu | unknown |" in markdown
    assert "| Tầng 1 · Flash | unknown (unknown) |" in markdown
    assert "| Tổng chi phí | unknown |" in markdown
    assert "| Cache hit | unknown (unknown) |" in markdown
    assert "$0" not in markdown


def test_partial_stats_keep_known_subtotal_separate_from_unknown_total():
    markdown = demo.format_stats_markdown({
        "total_cost_usd": None, "known_cost_usd": 1.25, "unknown_cost_requests": 2,
    })
    assert "| Tổng chi phí | unknown |" in markdown
    assert "| Chi phí đã biết | $1.25000000 |" in markdown
    assert "| Yêu cầu chưa rõ chi phí | 2 |" in markdown
    assert "$0" not in markdown


def test_build_demo_explains_how_to_install_missing_gradio(monkeypatch):
    monkeypatch.setitem(sys.modules, "gradio", None)
    with pytest.raises(ImportError, match="pip install gradio"):
        demo.build_demo()


def test_hint_mode_strips_solution_text_from_raw_client_trace():
    secret_solution = "Đáp án cuối cùng là 23"
    transport = Mock(
        return_value=_completion(
            content="Em hãy tính phép chia trước nhé?",
            x_router={
                "mode": "hint",
                "trace": [
                    {"step": "solve", "tier": "pro", "attempt": 1, "text": secret_solution, "cost_usd": 0.01},
                    {"step": "tutor", "tier": "pro", "attempt": 1, "text": "Gợi ý", "cost_usd": 0.005},
                ],
            },
        )
    )
    res = ProxyDemoClient(transport=transport).ask(QUESTION, mode="hint")
    assert all("text" not in step and "solution" not in step for step in res["trace"])
    assert secret_solution not in str(res["trace"])
