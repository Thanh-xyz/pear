"""Offline mechanism checks, not evidence of mathematical verification quality."""
import socket

import pytest

from src.routers.cascade import run_self_verify_cascade


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network is forbidden in self-verify mechanism tests")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)


@pytest.mark.parametrize("responses,tiers,answer,verdicts", [
    (["Local solution: 42", "CÓ"], ["local", "local"],
     "Localsolution:42", [True]),
    (["Local solution: 41", "KHÔNG", "Flash solution: 42", "CÓ"],
     ["local", "local", "flash", "flash"], "Flashsolution:42", [False, True]),
    (["Local solution: 41", "maybe", "Flash solution: 43", "unclear", "42"],
     ["local", "local", "flash", "flash", "pro"], "42", [None, None]),
])
def test_verify_has_original_question_and_same_tier_solution(responses, tiers, answer, verdicts):
    question = "Đề gốc:\nTính 6 × 7. Giữ nguyên ký hiệu $x^2$ và xuống dòng.\n"
    calls = []

    def generate_fn(**kwargs):
        calls.append(kwargs)
        return responses[len(calls) - 1], None

    result = run_self_verify_cascade(generate_fn, question)
    assert result["answer"] == answer
    assert result["final_tier"] == tiers[-1]
    assert result["tiers_invoked"] == tiers
    assert result["calls_count"] == len(calls) == len(responses)
    assert [s["response"] for s in result["trace"]] == responses
    assert [s["tier"] for s in result["trace"]] == tiers
    assert [s["verdict"] for s in result["trace"] if s.get("kind") == "verify"] == verdicts
    for i, call in enumerate(calls):
        assert call["tier"] == tiers[i]
        if result["trace"][i].get("kind") == "verify":
            assert question in call["prompt"]
            assert responses[i - 1] in call["prompt"]
            assert call["tier"] == calls[i - 1]["tier"]
            # Do not carry a rejected earlier-tier solution into a later check.
            if i == 3:
                assert responses[0] not in call["prompt"]
        else:
            assert call["prompt"] == question
    assert result["latency_s"] is result["known_latency_s"] is result["cost_usd"] is None
    assert result["unknown_latency_count"] == len(calls)


@pytest.mark.parametrize("empty", ["", " \t\n"])
@pytest.mark.parametrize("empty_tiers", [("local",), ("flash",), ("local", "flash")])
def test_empty_solution_cannot_be_accepted_even_when_verifier_says_yes(empty, empty_tiers):
    calls = []

    def generate_fn(*, tier, prompt):
        calls.append((tier, prompt))
        is_verify = prompt != "original question"
        # Always dispatch Verify for cheap tiers, including empty responses.
        if is_verify:
            return ("CÓ" if tier in empty_tiers else "KHÔNG"), {}
        return (empty if tier in empty_tiers else "42"), {}

    result = run_self_verify_cascade(generate_fn, "original question")
    assert result["final_tier"] == "pro" and result["answer"] == "42"
    assert result["calls_count"] == len(calls) == 5
    assert result["tiers_invoked"] == ["local", "local", "flash", "flash", "pro"]
    assert [s.get("kind") for s in result["trace"]] == [None, "verify", None, "verify", None]
    for i in (1, 3):
        assert result["trace"][i]["verdict"] is (result["trace"][i]["tier"] in empty_tiers)
    assert result["unknown_latency_count"] == 5
    assert result["latency_s"] is result["known_latency_s"] is result["cost_usd"] is None
