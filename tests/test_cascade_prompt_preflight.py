"""Offline input contract: validate questions, never rewrite valid prompts."""
import socket

import pytest

from src.routers.cascade import run_self_consistency_cascade, run_self_verify_cascade


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network is forbidden in prompt preflight tests")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)


@pytest.mark.parametrize("runner", [run_self_consistency_cascade, run_self_verify_cascade])
@pytest.mark.parametrize("prompt", [
    None, True, False, 0, 1, 1.5, [], ["q"], {}, {"prompt": "q"},
    "", " ", "\t\r\n", "\u00a0\u2003", b"q", ("q",),
])
def test_invalid_prompt_raises_before_dispatch(runner, prompt):
    calls = []

    def generate_fn(**kwargs):
        calls.append(kwargs)
        return "42", {}

    with pytest.raises(ValueError, match="prompt.*nonempty string"):
        runner(generate_fn, prompt)
    assert calls == []


@pytest.mark.parametrize("mode,responses,tiers,answer", [
    ("consistency", ["42", "42", "7"], ["local"] * 3, "42"),
    ("consistency", ["1", "2", "3", "42", "42", "7"],
     ["local"] * 3 + ["flash"] * 3, "42"),
    ("consistency", ["1", "2", "3", "4", "5", "6", "7", "8", "42"],
     ["local"] * 3 + ["flash"] * 3 + ["pro"] * 3, "42"),
    ("verify", ["42", "CÓ"], ["local"] * 2, "42"),
    ("verify", ["1", "KHÔNG", "42", "CÓ"],
     ["local"] * 2 + ["flash"] * 2, "42"),
    ("verify", ["1", "KHÔNG", "2", "maybe", "42"],
     ["local"] * 2 + ["flash"] * 2 + ["pro"], "42"),
])
def test_valid_prompt_preserved_through_acceptance_and_terminal_fallback(mode, responses, tiers, answer):
    prompt = " \tĐề gốc: Tính 6 × 7.\nGiữ $x^2$ và \\frac{a}{b}.\n\u2003 "
    calls = []

    def generate_fn(**kwargs):
        calls.append(kwargs)
        return responses[len(calls) - 1], None

    runner = run_self_consistency_cascade if mode == "consistency" else run_self_verify_cascade
    result = runner(generate_fn, prompt)
    assert set(result) == {"answer", "final_tier", "latency_s", "known_latency_s",
                           "unknown_latency_count", "cost_usd", "calls_count",
                           "tiers_invoked", "trace"}
    assert result["answer"] == answer
    assert result["final_tier"] == tiers[-1]
    assert result["tiers_invoked"] == tiers
    assert result["calls_count"] == len(calls) == len(responses)
    assert result["cost_usd"] is result["latency_s"] is result["known_latency_s"] is None
    assert result["unknown_latency_count"] == len(calls)
    for i, (call, step) in enumerate(zip(calls, result["trace"])):
        assert call["tier"] == step["tier"] == tiers[i]
        assert step["response"] == responses[i]
        assert step["latency_s"] is step["cost_usd"] is None
        if mode == "verify" and i in (1, 3):
            assert call["prompt"] == (
                f"Đề bài gốc:\n{prompt}\n\nLời giải đang xét:\n{responses[i - 1]}\n\n"
                "Lời giải trên có đúng với đề bài gốc không? Trả lời CÓ/KHÔNG"
            )
            assert set(step) == {"tier", "response", "latency_s", "cost_usd", "kind", "verdict"}
            assert step["kind"] == "verify"
            assert step["verdict"] is {"CÓ": True, "KHÔNG": False}.get(responses[i])
        else:
            assert call["prompt"] == prompt
            assert set(step) == {"tier", "response", "latency_s", "cost_usd"}
        if mode == "consistency":
            assert call["temperature"] == 0.7
