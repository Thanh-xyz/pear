"""R7: Cost-aware thresholding and constrained threshold selection for probabilistic routers.

Supports:
- Budget-constrained threshold selection: maximize accuracy subject to modeled cost <= X USD / 1,000 queries.
- Accuracy-constrained threshold selection: minimize modeled cost subject to accuracy >= target (e.g., 95% of B2).
- Cost-sensitive utility routing: pick tier maximizing P(correct_tier) - lambda * normalized_cost_tier.
"""
from __future__ import annotations

import math
from numbers import Real
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

from src.routers.base import Router, _probabilities, _questions, validate_threshold

_TOL = 1e-12


def _finite_nonneg(value: Any) -> float | None:
    if value is None or isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        return None
    x = float(value)
    return x if math.isfinite(x) and x >= 0.0 else None


def _extract_sweep_records(
    sweep_df: pd.DataFrame | Sequence[Mapping[str, Any]],
) -> list[dict[str, float]]:
    frame = pd.DataFrame(sweep_df)
    if frame.empty:
        return []
    cost_col = None
    for cand in ("cost_mean_usd", "cost_usd", "cost_total_usd"):
        if cand in frame.columns:
            cost_col = cand
            break
    if cost_col is None or "accuracy" not in frame.columns or "threshold" not in frame.columns:
        raise ValueError("sweep_df must contain threshold, accuracy, and a cost column")

    records: list[dict[str, float]] = []
    for row in frame.to_dict("records"):
        tau = _finite_nonneg(row.get("threshold"))
        acc = _finite_nonneg(row.get("accuracy"))
        cost = _finite_nonneg(row.get(cost_col))
        if tau is None or acc is None or cost is None:
            continue
        if cost_col == "cost_total_usd":
            n_rows = _finite_nonneg(row.get("scope_rows")) or _finite_nonneg(row.get("n_rows"))
            if not n_rows or n_rows <= 0:
                raise ValueError("cost_total_usd requires positive scope_rows or n_rows")
            cost_mean = cost / n_rows
        else:
            cost_mean = cost
        records.append({
            "threshold": tau,
            "accuracy": acc,
            "cost_mean_usd": cost_mean,
            "cost_per_1k_usd": cost_mean * 1000.0,
        })
    return records


def select_threshold_under_budget(
    sweep_df: pd.DataFrame | Sequence[Mapping[str, Any]],
    max_cost_per_1k_usd: float,
) -> dict[str, Any]:
    """Select threshold maximizing accuracy subject to modeled cost <= max_cost_per_1k_usd."""
    budget = _finite_nonneg(max_cost_per_1k_usd)
    if budget is None:
        raise ValueError("max_cost_per_1k_usd must be a finite non-negative number")
    records = _extract_sweep_records(sweep_df)
    feasible = [r for r in records if r["cost_per_1k_usd"] <= budget + _TOL]
    if not feasible:
        return {
            "feasible": False,
            "constraint": "max_cost_per_1k_usd",
            "max_cost_per_1k_usd": budget,
            "threshold": None,
            "accuracy": None,
            "cost_mean_usd": None,
            "cost_per_1k_usd": None,
        }
    best = max(feasible, key=lambda r: (r["accuracy"], -r["cost_per_1k_usd"], -r["threshold"]))
    return {
        "feasible": True,
        "constraint": "max_cost_per_1k_usd",
        "max_cost_per_1k_usd": budget,
        **best,
    }


def select_threshold_for_target_accuracy(
    sweep_df: pd.DataFrame | Sequence[Mapping[str, Any]],
    target_accuracy: float,
) -> dict[str, Any]:
    """Select threshold minimizing modeled cost subject to accuracy >= target_accuracy."""
    target = _finite_nonneg(target_accuracy)
    if target is None or target > 1.0 + _TOL:
        raise ValueError("target_accuracy must be a finite number in [0, 1]")
    records = _extract_sweep_records(sweep_df)
    feasible = [r for r in records if r["accuracy"] >= target - _TOL]
    if not feasible:
        return {
            "feasible": False,
            "constraint": "target_accuracy",
            "target_accuracy": target,
            "threshold": None,
            "accuracy": None,
            "cost_mean_usd": None,
            "cost_per_1k_usd": None,
        }
    best = min(feasible, key=lambda r: (r["cost_per_1k_usd"], -r["accuracy"], r["threshold"]))
    return {
        "feasible": True,
        "constraint": "target_accuracy",
        "target_accuracy": target,
        **best,
    }


class CostAwareThresholdRouter(Router):
    """R7 cost-sensitive wrapper around any fitted probabilistic Router.

    Given per-tier modeled reference costs (c0, c1, c2) normalized by max(c),
    selects argmax_t [P(correct_t | x) - lambda_cost * normalized_cost_t].
    When called via route(questions, threshold), `threshold` acts as the
    trade-off parameter lambda_cost in [0, 1] (0 = accuracy-maximizing,
    higher = stronger preference for cheaper tiers).
    """

    def __init__(
        self,
        base_router: Router,
        tier_costs: Sequence[float] = (0.0, 0.000192, 0.000399),
    ) -> None:
        if len(tier_costs) != 3:
            raise ValueError("tier_costs must have length 3 (local, flash, pro)")
        costs = np.asarray(tier_costs, dtype=float)
        if not np.all(np.isfinite(costs)) or np.any(costs < 0.0):
            raise ValueError("tier_costs must be finite non-negative floats")
        self.base_router = base_router
        self.tier_costs = tuple(float(c) for c in costs)
        max_cost = float(np.max(costs))
        self.normalized_costs = (costs / max_cost) if max_cost > 0.0 else np.zeros(3, dtype=float)

    def fit(self, train_rows):
        self.base_router.fit(train_rows)
        return self

    def predict_proba(self, questions):
        return self.base_router.predict_proba(questions)

    def route_with_lambda(self, questions, lambda_cost: float) -> list[int]:
        questions = _questions(questions)
        lam = _finite_nonneg(lambda_cost)
        if lam is None:
            raise ValueError("lambda_cost must be a finite non-negative number")
        probs = _probabilities(self.predict_proba(questions), len(questions))
        utilities = probs - lam * self.normalized_costs[None, :]
        # Tie-break toward cheaper tier (np.argmax picks first maximum)
        return [int(np.argmax(row)) for row in utilities]

    def route(self, questions, threshold) -> list[int]:
        lam = validate_threshold(threshold)
        return self.route_with_lambda(questions, lambda_cost=lam)
