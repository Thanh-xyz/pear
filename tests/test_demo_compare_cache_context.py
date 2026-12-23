"""Cache interpretation in the registered compare callback; synthetic, offline only."""
from threading import Barrier
from unittest.mock import Mock

import pytest

from demo import ProxyDemoClient, build_demo
from test_demo_ui_wiring import COMPARE, completion, gr, offline_only


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize("missing", [(), ("cost_usd",), ("latency_ms",),
                                    ("cost_usd", "latency_ms")])
def test_compare_cache_context(gr, mode, cached, missing):
    rendezvous = Barrier(2, timeout=5)

    def respond(method, path, payload):
        # Both requests must start before either can finish: still parallel.
        rendezvous.wait()
        response = completion(payload)
        router = response["x_router"]
        router["cached"] = cached if payload["model"] == "auto" else False
        if payload["model"] == "auto":
            router["cost_usd"] = 0 if cached else 0.01
            for key in missing:
                router.pop(key)
        response["private_raw"] = "PRIVATE_RAW_RESPONSE"
        return response

    transport = Mock(side_effect=respond)
    build_demo(ProxyDemoClient(transport=transport))
    binding = gr.event(COMPARE, "click")
    summary_node, _, auto_node, _, pro_node = gr.find("Markdown", COMPARE)
    displayed = binding.invoke("Cùng đề", mode)
    summary = displayed[summary_node]
    assert binding.outputs == [auto_node, pro_node, summary_node]
    assert transport.call_count == 2
    for model in ("auto", "pro"):
        transport.assert_any_call("POST", "/v1/chat/completions", {
            "model": model, "mode": mode,
            "messages": [{"role": "user", "content": "Cùng đề"}],
        })
    cost = "unknown (unknown)" if "cost_usd" in missing else (
        "$0.04000000 (100.00%)" if cached else "$0.03000000 (75.00%)")
    latency = "unknown" if "latency_ms" in missing else "200.00 ms"
    assert summary.startswith(
        f"**Chênh lệch (Pro − Auto)** · Chi phí {cost} · Độ trễ {latency}\n\n")
    if cached:
        assert "**Auto: cache hit**" in summary
        assert "Chênh lệch gồm lợi ích cache" in summary
        assert "không phải mức tiết kiệm inference thuần" in summary
        assert "không phải so sánh hai lượt inference tương đương" in summary
        assert "cache miss" not in summary
    else:
        assert "**Auto: cache miss · chạy inference**" in summary
        assert "không phải benchmark chính thức" in summary
        assert "lợi ích cache" not in summary
        assert "cache hit" not in summary
    assert ("**Cache hit**" in displayed[auto_node]) is cached
    assert "**Cache hit**" not in displayed[pro_node]
    for model, node in (("auto", auto_node), ("pro", pro_node)):
        assert f"{model}:{mode}:answer" in displayed[node]
        assert f"**Chế độ** {mode}" in displayed[node]
    assert "PRIVATE" not in "\n".join(displayed.values())
    assert "route:" not in summary and "answer" not in summary
    gr.launch.assert_not_called()
