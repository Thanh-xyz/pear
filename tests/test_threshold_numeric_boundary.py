"""Offline numeric-boundary regression for the two R7 selectors."""
import math

import pandas as pd
import pytest

from src.routers.threshold import (
    select_threshold_for_target_accuracy,
    select_threshold_under_budget,
)

HUGE = 10**10000
SELECTORS = [select_threshold_under_budget, select_threshold_for_target_accuracy]


def row(**updates):
    return {"threshold": 0.5, "accuracy": 0.9, "cost_mean_usd": 0.001, **updates}


@pytest.mark.parametrize("selector", SELECTORS)
@pytest.mark.parametrize("invalid", [HUGE, -HUGE], ids=["huge", "negative-huge"])
def test_huge_constraints_raise_value_error(selector, invalid):
    with pytest.raises(ValueError, match="finite"):
        selector([row()], invalid)


@pytest.mark.parametrize("selector", SELECTORS)
@pytest.mark.parametrize("field", ["threshold", "accuracy", "cost_mean_usd", "cost_usd", "cost_total_usd"])
@pytest.mark.parametrize("as_frame", [False, True], ids=["records", "object-frame"])
def test_huge_metrics_are_ineligible(selector, field, as_frame):
    bad = row(**{field: HUGE})
    if field == "cost_total_usd":
        bad["scope_rows"] = 1
    rows = [bad]
    if as_frame:
        rows = pd.DataFrame(rows, dtype=object)
    result = selector(rows, 1.0 if selector is select_threshold_under_budget else 0.8)
    assert result["feasible"] is False
    assert result["threshold"] is None


@pytest.mark.parametrize("selector", SELECTORS)
@pytest.mark.parametrize("field", ["threshold", "accuracy", "cost_mean_usd"])
def test_huge_metric_does_not_hide_valid_row(selector, field):
    result = selector([row(**{field: HUGE}), row()], 1.0 if selector is select_threshold_under_budget else 0.8)
    assert result["feasible"] is True
    assert result["threshold"] == 0.5
    assert result["cost_per_1k_usd"] == 1.0


@pytest.mark.parametrize("selector", SELECTORS)
@pytest.mark.parametrize("count,total,expected", [
    (HUGE, 1.0, 0.0),
    (10**309, 1e308, 0.1),
], ids=["underflow", "representable-ratio"])
def test_huge_exact_counts_produce_finite_cost(selector, count, total, expected):
    rows = [{"threshold": 0.5, "accuracy": 0.9, "cost_total_usd": total, "scope_rows": count}]
    result = selector(rows, 1000.0 if selector is select_threshold_under_budget else 0.8)
    assert result["feasible"] is True
    assert result["cost_mean_usd"] == pytest.approx(expected)
    assert math.isfinite(result["cost_mean_usd"])
    assert math.isfinite(result["cost_per_1k_usd"])


@pytest.mark.parametrize("selector", SELECTORS)
def test_huge_counts_must_agree_exactly(selector):
    rows = [row(scope_rows=HUGE, n_rows=HUGE + 1)]
    with pytest.raises(ValueError, match="disagree"):
        selector(rows, 1.0)


@pytest.mark.parametrize("selector", SELECTORS)
@pytest.mark.parametrize("count", [0, -HUGE, True, 1.5], ids=["zero", "negative-huge", "boolean", "fractional"])
def test_invalid_counts_raise_value_error(selector, count):
    with pytest.raises(ValueError, match="positive integer"):
        selector([row(scope_rows=count)], 1.0)


@pytest.mark.parametrize("selector", SELECTORS)
def test_usd_per_thousand_overflow_is_not_feasible(selector):
    with pytest.raises(ValueError, match="USD/1000 overflows"):
        selector([row(cost_mean_usd=1e308)], 1.0)


@pytest.mark.parametrize("selector", SELECTORS)
def test_cost_units_reconcile_with_huge_count(selector):
    rows = [row(cost_mean_usd=0.1, cost_total_usd=1e308, scope_rows=10**309)]
    result = selector(rows, 100.0 if selector is select_threshold_under_budget else 0.8)
    assert result["cost_per_1k_usd"] == pytest.approx(100.0)
    rows[0]["cost_mean_usd"] = 0.2
    with pytest.raises(ValueError, match="inconsistent cost"):
        selector(rows, 1.0)


@pytest.mark.parametrize("selector", SELECTORS)
def test_ties_and_unit_conversion_remain_unchanged(selector):
    rows = [row(threshold=0.8), row(threshold=0.2), row(threshold=0.1, cost_mean_usd=0.002)]
    result = selector(rows, 2.0 if selector is select_threshold_under_budget else 0.8)
    assert result["threshold"] == 0.2
    assert result["cost_mean_usd"] == 0.001
    assert result["cost_per_1k_usd"] == 1.0
