"""Unit tests for src/routers/threshold.py (R7)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.routers.base import Router
from src.routers.threshold import (
    CostAwareThresholdRouter,
    select_threshold_for_target_accuracy,
    select_threshold_under_budget,
)


class _DummyProbRouter(Router):
    def __init__(self, probs):
        self._probs = np.asarray(probs, dtype=float)

    def predict_proba(self, questions):
        return self._probs[: len(questions)]


def _sweep_df() -> pd.DataFrame:
    return pd.DataFrame([
        {"threshold": 0.2, "accuracy": 0.65, "cost_mean_usd": 0.00005},
        {"threshold": 0.5, "accuracy": 0.85, "cost_mean_usd": 0.00012},
        {"threshold": 0.7, "accuracy": 0.94, "cost_mean_usd": 0.00018},
        {"threshold": 0.9, "accuracy": 0.98, "cost_mean_usd": 0.00035},
    ])


def test_select_threshold_under_budget():
    res = select_threshold_under_budget(_sweep_df(), max_cost_per_1k_usd=0.15)
    assert res["feasible"] is True
    assert res["threshold"] == pytest.approx(0.5)
    assert res["accuracy"] == pytest.approx(0.85)

    infeasible = select_threshold_under_budget(_sweep_df(), max_cost_per_1k_usd=0.01)
    assert infeasible["feasible"] is False
    assert infeasible["threshold"] is None


def test_select_threshold_for_target_accuracy():
    res = select_threshold_for_target_accuracy(_sweep_df(), target_accuracy=0.90)
    assert res["feasible"] is True
    assert res["threshold"] == pytest.approx(0.7)
    assert res["cost_per_1k_usd"] == pytest.approx(0.18)

    infeasible = select_threshold_for_target_accuracy(_sweep_df(), target_accuracy=0.995)
    assert infeasible["feasible"] is False
    assert infeasible["threshold"] is None


def test_cost_aware_threshold_router_utility_tradeoff():
    probs = [
        [0.80, 0.95, 0.98],  # easy: small accuracy gain for flash/pro
        [0.10, 0.90, 0.95],  # medium: big jump at flash
        [0.05, 0.20, 0.95],  # hard: big jump at pro
    ]
    router = CostAwareThresholdRouter(_DummyProbRouter(probs), tier_costs=(0.0, 0.5, 1.0))
    # lambda = 0 -> pure accuracy maximizer -> all Pro
    assert router.route(["q1", "q2", "q3"], threshold=0.0) == [2, 2, 2]
    # lambda = 0.5 -> normalized costs (0, 0.5, 1.0):
    # q1: [0.80, 0.70, 0.48] -> 0 (local)
    # q2: [0.10, 0.65, 0.45] -> 1 (flash)
    # q3: [0.05, -0.05, 0.45] -> 2 (pro)
    assert router.route(["q1", "q2", "q3"], threshold=0.5) == [0, 1, 2]
    # lambda = 1.0 -> strong cost penalty -> [0, 1, 0]
    assert router.route(["q1", "q2", "q3"], threshold=1.0) == [0, 1, 0]
