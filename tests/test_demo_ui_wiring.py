"""Exercise registered Gradio callbacks offline, not a browser/rendering test."""
from __future__ import annotations

from collections import Counter
import socket
import sys
from types import ModuleType
from unittest.mock import Mock

import httpx
import pytest

from demo import DEMO_QUESTIONS, ProxyDemoClient, build_demo


class FakeGradio(ModuleType):
    """Small recording double: no Gradio import, event loop or server."""

    def __init__(self):
        super().__init__("gradio")
        self.nodes = []
        self.bindings = []
        self.stack = []
        self.launch = Mock(side_effect=AssertionError("launch forbidden"))
        for kind in ("Blocks", "Tab", "Dropdown", "Textbox", "Radio", "Button",
                     "Markdown", "Accordion", "Row", "Column"):
            setattr(self, kind, self.factory(kind))

    def factory(self, kind):
        def create(*args, **kwargs):
            node = Node(self, kind, args, kwargs)
            self.nodes.append(node)
            return node
        return create

    def find(self, kind, tab=None):
        return [node for node in self.nodes if node.kind == kind
                and (tab is None or node.tab == tab)]

    def event(self, tab, event):
        matches = [binding for binding in self.bindings
                   if binding.source.tab == tab and binding.event == event]
        assert len(matches) == 1
        return matches[0]


class Node:
    def __init__(self, owner, kind, args, kwargs):
        self.owner, self.kind, self.args, self.kwargs = owner, kind, args, kwargs
        self.parents = tuple(owner.stack)
        self.tab = next((p.args[0] for p in reversed(self.parents) if p.kind == "Tab"), None)

    def __enter__(self):
        self.owner.stack.append(self)
        return self

    def __exit__(self, *exc):
        assert self.owner.stack.pop() is self

    def change(self, fn, inputs=None, outputs=None):
        self.bind("change", fn, inputs, outputs)

    def click(self, fn, inputs=None, outputs=None):
        self.bind("click", fn, inputs, outputs)

    def bind(self, event, fn, inputs, outputs):
        self.owner.bindings.append(Binding(self, event, fn, inputs, outputs))

    def launch(self, *args, **kwargs):
        return self.owner.launch(*args, **kwargs)


class Binding:
    def __init__(self, source, event, fn, inputs, outputs):
        self.source, self.event, self.fn = source, event, fn
        self.inputs = self.normalize(inputs)
        self.outputs = self.normalize(outputs)

    @staticmethod
    def normalize(value):
        return [] if value is None else value if isinstance(value, list) else [value]

    def invoke(self, *values):
        assert len(values) == len(self.inputs)
        result = self.fn(*values)
        values_out = [result] if len(self.outputs) == 1 else result
        return dict(zip(self.outputs, values_out, strict=True))


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network/default HTTP transport forbidden in UI wiring tests")

    for name in ("socket", "create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
        monkeypatch.setattr(socket, name, forbidden)
    monkeypatch.setattr(ProxyDemoClient, "_http", forbidden)
    monkeypatch.setattr(httpx, "request", forbidden)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", forbidden)


@pytest.fixture
def gr(monkeypatch):
    fake = FakeGradio()
    monkeypatch.setitem(sys.modules, "gradio", fake)
    return fake


TUTOR = "Gia sư Toán"
COMPARE = "So sánh (Auto vs Pro)"
STATS = "Thống kê"


def test_build_records_three_tabs_and_bindings_without_io_or_launch(gr):
    transport = Mock(side_effect=AssertionError("eager transport forbidden"))
    app = build_demo(ProxyDemoClient(transport=transport))
    assert app is gr.find("Blocks")[0]
    assert app.kwargs == {"title": TUTOR, "analytics_enabled": False}
    assert [tab.args[0] for tab in gr.find("Tab")] == [TUTOR, COMPARE, STATS]
    assert Counter(b.event for b in gr.bindings) == {"change": 2, "click": 3}
    assert [n.args[0] for n in gr.find("Button")] == [
        "Hỏi gia sư", "So sánh song song", "Làm mới thống kê",
    ]
    assert gr.find("Accordion", TUTOR)[0].kwargs["open"] is False
    transport.assert_not_called()
    gr.launch.assert_not_called()


def test_build_with_default_client_is_also_lazy(gr):
    assert build_demo(base_url="http://invalid.invalid") is gr.find("Blocks")[0]
    gr.launch.assert_not_called()


@pytest.mark.parametrize("tab", [TUTOR, COMPARE])
def test_sample_selection_targets_its_own_question_and_has_no_transport(gr, tab):
    transport = Mock(side_effect=AssertionError("sample must not query proxy"))
    build_demo(ProxyDemoClient(transport=transport))
    binding = gr.event(tab, "change")
    dropdown, = gr.find("Dropdown", tab)
    question, = gr.find("Textbox", tab)
    assert binding.inputs == [dropdown]
    assert binding.outputs == [question]
    assert [key for label, key in dropdown.kwargs["choices"]] == [q["id"] for q in DEMO_QUESTIONS]
    for sample in DEMO_QUESTIONS:
        assert binding.invoke(sample["id"]) == {question: sample["question"]}
    assert binding.invoke(None) == {question: ""}
    transport.assert_not_called()


def completion(payload):
    model, mode = payload["model"], payload["mode"]
    tier = "flash" if model == "auto" else model
    return {
        "choices": [{"message": {"content": f"{model}:{mode}:answer"}}],
        "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18},
        "x_router": {
            "tier": tier, "mode": mode, "cached": model == "auto", "route_reason": f"route:{model}",
            "cost_usd": 0.04 if model == "pro" else 0.01,
            "latency_ms": 300 if model == "pro" else 100, "router_ms": 2,
            "trace": [{"step": "solve", "tier": tier, "attempt": 2,
                       "cost_usd": None, "latency_ms": 75,
                       "text": "PRIVATE_WORKED_TEXT", "solution": "PRIVATE_WORKED_SOLUTION"}],
        },
    }


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("model,tier,label", [
    ("auto", "flash", "Tầng 1 · Flash"), ("local", "local", "Tầng 0 · Local"),
    ("flash", "flash", "Tầng 1 · Flash"), ("pro", "pro", "Tầng 2 · Pro"),
])
def test_submit_registered_inputs_and_output_order(gr, mode, model, tier, label):
    transport = Mock(side_effect=lambda method, path, payload: completion(payload))
    build_demo(ProxyDemoClient(transport=transport))
    binding = gr.event(TUTOR, "click")
    question, = gr.find("Textbox", TUTOR)
    mode_radio, model_radio = gr.find("Radio", TUTOR)
    assert mode_radio.kwargs["choices"] == ["full", "hint"]
    assert mode_radio.kwargs["value"] == "full"
    assert model_radio.kwargs["choices"] == ["auto", "local", "flash", "pro"]
    assert model_radio.kwargs["value"] == "auto"
    assert binding.inputs == [question, mode_radio, model_radio]
    badge, answer, metrics, trace = gr.find("Markdown", TUTOR)
    assert binding.outputs == [badge, answer, metrics, trace]
    assert any(p.kind == "Accordion" for p in trace.parents)
    displayed = binding.invoke("Câu hỏi riêng", mode, model)
    transport.assert_called_once_with("POST", "/v1/chat/completions", {
        "model": model, "mode": mode, "messages": [{"role": "user", "content": "Câu hỏi riêng"}],
    })
    assert displayed[badge] == f"**{label}**" + (" · **Cache hit**" if model == "auto" else "")
    assert displayed[answer] == f"{model}:{mode}:answer"
    cost, latency = ("0.04000000", "300.00") if model == "pro" else ("0.01000000", "100.00")
    assert displayed[metrics] == (
        f"**Chi phí** ${cost} · **Độ trễ** {latency} ms · **Router** 2.00 ms\n\n"
        f"**Token** vào 11 · ra 7 · tổng 18\n\n"
        f"**Chế độ** {mode} · **Lý do chọn tầng** route:{model}"
    )
    assert displayed[trace] == f"1. **solve** · {tier} · lần 2 · unknown · 75.00 ms"
    assert "PRIVATE_WORKED" not in displayed[trace]
    gr.launch.assert_not_called()


@pytest.mark.parametrize("mode", ["full", "hint"])
def test_compare_callback_keeps_question_mode_and_auto_pro_panel_order(gr, mode):
    transport = Mock(side_effect=lambda method, path, payload: completion(payload))
    build_demo(ProxyDemoClient(transport=transport))
    binding = gr.event(COMPARE, "click")
    assert binding.inputs == [*gr.find("Textbox", COMPARE), *gr.find("Radio", COMPARE)]
    summary, auto_heading, auto, pro_heading, pro = gr.find("Markdown", COMPARE)
    assert auto_heading.args == ("### Auto",)
    assert pro_heading.args == ("### Pro",)
    assert binding.outputs == [auto, pro, summary]
    displayed = binding.invoke("Cùng một câu hỏi", mode)
    expected = [{"model": model, "mode": mode,
                 "messages": [{"role": "user", "content": "Cùng một câu hỏi"}]}
                for model in ("auto", "pro")]
    assert transport.call_count == 2
    for payload in expected:
        transport.assert_any_call("POST", "/v1/chat/completions", payload)
    for node, model, label, cost in ((auto, "auto", "Tầng 1 · Flash", "0.01000000"),
                                    (pro, "pro", "Tầng 2 · Pro", "0.04000000")):
        assert displayed[node].startswith(f"**{label}**")
        assert f"\n\n{model}:{mode}:answer\n\n" in displayed[node]
        assert f"**Chi phí** ${cost}" in displayed[node]
        assert f"**Chế độ** {mode}" in displayed[node]
        assert "PRIVATE_WORKED" not in displayed[node]
    assert displayed[summary] == (
        "**Chênh lệch (Pro − Auto)** · Chi phí $0.03000000 (75.00%) · Độ trễ 200.00 ms"
        "\n\n**Auto: cache hit** — dùng lại câu trả lời đã lưu. "
        "Chênh lệch gồm lợi ích cache, không phải mức tiết kiệm inference thuần "
        "và không phải so sánh hai lượt inference tương đương."
    )


def test_stats_refresh_binding_gets_stats_only_on_click(gr):
    transport = Mock(return_value={"total_requests": 37, "tier_counts": {"pro": 9}})
    build_demo(ProxyDemoClient(transport=transport))
    transport.assert_not_called()
    binding = gr.event(STATS, "click")
    stats, = gr.find("Markdown", STATS)
    assert binding.inputs == []
    assert binding.outputs == [stats]
    displayed = binding.invoke()
    transport.assert_called_once_with("GET", "/stats", None)
    assert "| Tổng yêu cầu | 37 |" in displayed[stats]
    assert "| Tầng 2 · Pro | 9 (unknown) |" in displayed[stats]
    assert "| Tổng chi phí | unknown |" in displayed[stats]
    gr.launch.assert_not_called()


@pytest.mark.parametrize("payload,expected", [
    (None, "payload /stats không hợp lệ (unknown)"),
    ([1], "payload /stats không hợp lệ (unknown)"),
    ({"tier_counts": [1], "tier_percentages": True}, "| Tầng 0 · Local | unknown (unknown) |"),
    ({"cache_hit_rate": float("inf"), "latency_ms_p50": 10**400}, "| Độ trễ p50 | unknown |"),
    ({"total_cost_usd": None, "known_cost_usd": 0.25}, "| Chi phí đã biết | $0.25000000 |"),
])
def test_stats_callback_degrades_safely_with_fake_gradio_and_transport(gr, payload, expected):
    transport = Mock(return_value=payload)
    build_demo(ProxyDemoClient(transport=transport))
    transport.assert_not_called()
    stats, = gr.find("Markdown", STATS)
    displayed = gr.event(STATS, "click").invoke()[stats]
    assert expected in displayed
    assert "nan" not in displayed.lower() and "inf" not in displayed.lower()
    transport.assert_called_once_with("GET", "/stats", None)
    gr.launch.assert_not_called()
