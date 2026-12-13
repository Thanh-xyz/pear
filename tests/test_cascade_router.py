"""Unit tests for src/routers/cascade.py (R6)."""
from __future__ import annotations

import pytest

from src.routers.cascade import simulate_cascade_on_logs, sweep_cascade_thresholds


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
