"""Unit tests for src/routers/cascade.py (R6)."""
from __future__ import annotations

import pytest
import numpy as np

from src.routers.cascade import (majority_consensus, parse_verify_verdict, run_self_consistency_cascade,
                                 run_self_verify_cascade, simulate_cascade_on_logs, sweep_cascade_thresholds)


def _gen(outputs):
    def generate_fn(*, tier, prompt, **kwargs):
        response, cost = outputs[tier].pop(0)
        return response, {"latency_s": 1, "cost_usd": cost}
    return generate_fn


def test_self_consistency_votes_and_unknown_cost():
    res = run_self_consistency_cascade(_gen({"local": [("42", None), ("42", .1), ("7", .1)]}), "q")
    assert res["answer"] == "42" and res["tiers_invoked"] == ["local"] * 3
    assert res["cost_usd"] is None and res["latency_s"] == 3 and res["calls_count"] == 3


def test_self_consistency_escalates_and_ignores_empty():
    gen = _gen({"local": [("", .1), ("", .1), ("1", .1)],
                "flash": [("2", .1), ("3", .1), ("4", .1)],
                "pro": [("9", .1), ("9", .1), ("8", .1)]})
    res = run_self_consistency_cascade(gen, "q")
    assert res["tiers_invoked"] == ["local"] * 3 + ["flash"] * 3 + ["pro"] * 3
    assert majority_consensus(["", "", "1"]) is None


@pytest.mark.parametrize("accepted_tier", ["local", "flash", "pro"])
def test_self_consistency_custom_threshold_and_exact_trace(accepted_tier):
    tiers = ["local", "flash", "pro"]
    stop = tiers.index(accepted_tier)
    # Neither two votes nor three votes may satisfy a four-vote threshold.
    outputs = {"local": ["11", "11", "12", "13", "14"],
               "flash": ["21", "21", "21", "22", "23"],
               "pro": ["31", "32", "33", "34", "35"]}
    outputs[accepted_tier] = ["42", "42", "42", "42", "7"]
    calls = []

    def generate_fn(**kwargs):
        calls.append(kwargs)
        return outputs[kwargs["tier"]].pop(0), {"latency_s": .5, "cost_usd": .01}

    res = run_self_consistency_cascade(generate_fn, "q", k=5, min_votes=4, temperature=.25)
    expected_tiers = [tier for tier in tiers[:stop + 1] for _ in range(5)]
    assert calls == [{"tier": tier, "prompt": "q", "temperature": .25} for tier in expected_tiers]
    assert res["answer"] == "42" and res["final_tier"] == accepted_tier
    assert res["calls_count"] == len(expected_tiers) == len(res["trace"])
    assert res["tiers_invoked"] == expected_tiers
    assert [step["tier"] for step in res["trace"]] == expected_tiers
    assert [step["response"] for step in res["trace"]] == (
        (["11", "11", "12", "13", "14"] if stop >= 1 else [])
        + (["21", "21", "21", "22", "23"] if stop >= 2 else [])
        + ["42", "42", "42", "42", "7"])
    assert res["latency_s"] == .5 * len(expected_tiers)
    assert res["cost_usd"] == pytest.approx(.01 * len(expected_tiers))


@pytest.mark.parametrize("empty", [False, True])
def test_self_consistency_exhaustion_preserves_fallback_and_trace(empty):
    tiers = ["local", "flash", "pro"]
    responses = {tier: (["", " ", ""] if empty else [str(i * 3 + j) for j in range(3)])
                 for i, tier in enumerate(tiers)}
    expected = [response for tier in tiers for response in responses[tier]]
    res = run_self_consistency_cascade(
        _gen({tier: [(response, None) for response in responses[tier]] for tier in tiers}), "q")
    assert res["answer"] == (None if empty else "8")
    assert res["final_tier"] == "pro" and res["calls_count"] == 9
    assert res["tiers_invoked"] == [tier for tier in tiers for _ in range(3)]
    assert len(res["trace"]) == 9
    assert [step["response"] for step in res["trace"]] == expected
    assert [step["tier"] for step in res["trace"]] == res["tiers_invoked"]
    assert res["latency_s"] == 9 and res["cost_usd"] is None


@pytest.mark.parametrize("kwargs", [
    {"k": value} for value in [True, False, np.bool_(True), 0, -1, 3.0, 2.5, "3", None]
] + [
    {"min_votes": value} for value in [True, False, np.bool_(False), 0, -1, 4, 2.0, "2", None]
] + [
    {"temperature": value} for value in [True, False, np.bool_(True), float("nan"),
                                         float("inf"), -float("inf"), "0.7", None, 1j]
] + [{"k": 1}, {"k": 5, "min_votes": 6}])
def test_self_consistency_rejects_invalid_parameters_before_dispatch(kwargs):
    calls = []

    def generate_fn(**kwargs):
        calls.append(kwargs)
        pytest.fail("invalid parameters must not dispatch")

    with pytest.raises(ValueError):
        run_self_consistency_cascade(generate_fn, "q", **kwargs)
    assert calls == []


def test_self_consistency_one_vote_and_integral_parameters():
    res = run_self_consistency_cascade(_gen({"local": [("42", None)]}), "q",
                                       k=np.int64(1), min_votes=np.int64(1), temperature=0)
    assert res["answer"] == "42" and res["calls_count"] == 1


def test_majority_consensus_backward_compatibility_and_threshold():
    assert majority_consensus([]) is None
    assert majority_consensus(["42"]) is None
    assert majority_consensus(["42", "42", "7"]) == "42"
    assert majority_consensus(["42", "42", "7"], min_votes=3) is None
    assert majority_consensus(["", "42"], min_votes=1) == "42"
    assert majority_consensus(["42", "7", "7", "42"]) == "42"


@pytest.mark.parametrize("min_votes", [True, np.bool_(False), 0, -1, 2.0, None])
def test_majority_consensus_rejects_invalid_threshold(min_votes):
    with pytest.raises(ValueError):
        majority_consensus(["42", "42"], min_votes=min_votes)


def test_self_verify_stop_escalate_and_malformed():
    assert parse_verify_verdict("CÓ") is True
    res = run_self_verify_cascade(_gen({"local": [("42", .1), ("CÓ", .1)]}), "q")
    assert res["final_tier"] == "local" and res["calls_count"] == 2
    res = run_self_verify_cascade(_gen({"local": [("42", .1), ("maybe", .1)],
                                        "flash": [("43", .1), ("KHÔNG", .1)],
                                        "pro": [("44", .1)]}), "q")
    assert res["tiers_invoked"] == ["local", "local", "flash", "flash", "pro"]


def _sample_logs() -> list[dict]:
    return [
        {
            "id": "q1",
            "pred_local": "42",
            "pred_flash": "42",
            "pred_pro": "42",
            "correct_local": True,
            "correct_flash": True,
            "correct_pro": True,
            "cost_usd_local": 0.0,
            "cost_usd_flash": 0.001,
            "cost_usd_pro": 0.005,
            "latency_s_local": 2.0,
            "latency_s_flash": 10.0,
            "latency_s_pro": 5.0,
        },
        {
            "id": "q2",
            "pred_local": "",  # missing pred -> must escalate even if p_local is high
            "pred_flash": "10",
            "pred_pro": "10",
            "correct_local": False,
            "correct_flash": True,
            "correct_pro": True,
            "cost_usd_local": 0.0,
            "cost_usd_flash": 0.001,
            "cost_usd_pro": 0.005,
            "latency_s_local": 3.0,
            "latency_s_flash": 10.0,
            "latency_s_pro": 5.0,
        },
        {
            "id": "q3",
            "pred_local": "1",
            "pred_flash": "2",
            "pred_pro": "3",
            "correct_local": False,
            "correct_flash": False,
            "correct_pro": True,
            "cost_usd_local": 0.0,
            "cost_usd_flash": 0.001,
            "cost_usd_pro": 0.005,
            "latency_s_local": 4.0,
            "latency_s_flash": 10.0,
            "latency_s_pro": 5.0,
        },
    ]


def test_pure_cascade_accumulates_cost_and_latency():
    logs = _sample_logs()
    res = simulate_cascade_on_logs(
        logs,
        p_local=[0.9, 0.9, 0.2],
        p_flash=[0.9, 0.9, 0.2],
        tau_accept_local=0.5,
        tau_accept_flash=0.5,
        tau_skip_local=0.0,
    )
    # q1 -> local (cost 0, lat 2)
    # q2 -> local failed (empty pred) -> flash (cost 0.001, lat 3+10=13)
    # q3 -> local (p=0.2) -> flash (p=0.2) -> pro (cost 0.001+0.005=0.006, lat 4+10+5=19)
    assert res["correct_count"] == 3
    assert res["cost_total_usd"] == pytest.approx(0.007)
    assert res["latency_mean_s"] == pytest.approx((2.0 + 13.0 + 19.0) / 3.0)
    assert res["final_tier_counts"] == {"local": 1, "flash": 1, "pro": 1}
    assert res["tier_invocation_rates"]["local"] == pytest.approx(1.0)
    assert res["mean_tiers_invoked"] == pytest.approx((1 + 2 + 3) / 3.0)


def test_hybrid_cascade_skips_local_for_hard_query():
    logs = _sample_logs()
    res = simulate_cascade_on_logs(
        logs,
        p_local=[0.9, 0.9, 0.2],
        p_flash=[0.9, 0.9, 0.2],
        tau_accept_local=0.5,
        tau_accept_flash=0.5,
        tau_skip_local=0.3,
    )
    # q3 has p_local=0.2 < 0.3 -> skips local! lat(q3) = 10 + 5 = 15 (saved 4s of local!)
    assert res["correct_count"] == 3
    assert res["latency_mean_s"] == pytest.approx((2.0 + 13.0 + 15.0) / 3.0)
    assert res["tier_invocation_rates"]["local"] == pytest.approx(2.0 / 3.0)


def test_sweep_cascade_thresholds():
    df = sweep_cascade_thresholds(
        _sample_logs(),
        p_local=[0.9, 0.9, 0.2],
        p_flash=[0.9, 0.9, 0.2],
        thresholds=[0.0, 0.5, 1.0],
    )
    assert len(df) == 3
    assert list(df["threshold"]) == [0.0, 0.5, 1.0]
