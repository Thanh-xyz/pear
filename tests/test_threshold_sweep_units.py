"""Synthetic-only selector input contract; no inference or real threshold lock."""
import numpy as np
import pandas as pd
import pytest

from src.routers.threshold import (
    select_threshold_for_target_accuracy,
    select_threshold_under_budget,
)


SELECTORS = [
    lambda rows: select_threshold_under_budget(rows, 1.0),
    lambda rows: select_threshold_for_target_accuracy(rows, 0.8),
]


def row(**updates):
    return dict(threshold=0.5, accuracy=0.9, cost_mean_usd=0.0002, **updates)


@pytest.mark.parametrize("select", SELECTORS)
@pytest.mark.parametrize("kind", ["cost_mean_usd", "cost_usd", "cost_total_usd", "all"])
@pytest.mark.parametrize("as_frame", [False, True])
def test_cost_representations_and_ties(select, kind, as_frame):
    # Exact cost/accuracy ties choose lower threshold; inferior accuracy loses.
    fixture = [(0.7, 0.9), (0.3, 0.9), (0.1, 0.8)]
    rows = []
    for tau, acc in fixture:
        item = dict(threshold=tau, accuracy=acc)
        if kind in ("cost_mean_usd", "all"):
            item["cost_mean_usd"] = 0.0002
        if kind in ("cost_usd", "all"):
            item["cost_usd"] = 0.0002
        if kind in ("cost_total_usd", "all"):
            item.update(cost_total_usd=0.002, scope_rows=10, n_rows=10.0)
        rows.append(item)
    result = select(pd.DataFrame(rows) if as_frame else rows)
    assert result["feasible"] is True
    assert result["threshold"] == 0.3
    assert result["cost_mean_usd"] == pytest.approx(0.0002)
    assert result["cost_per_1k_usd"] == pytest.approx(0.2)


@pytest.mark.parametrize("select", SELECTORS)
@pytest.mark.parametrize("field", ["accuracy", "threshold"])
@pytest.mark.parametrize("value", [-0.1, 1.0000000000001, np.inf, np.nan, None, True, "0.9"])
def test_invalid_probability_is_ineligible(select, field, value):
    item = row()
    item[field] = value
    result = select([item])
    assert result["feasible"] is False
    for key in ("threshold", "accuracy", "cost_mean_usd", "cost_per_1k_usd"):
        assert result[key] is None


@pytest.mark.parametrize("select", SELECTORS)
@pytest.mark.parametrize("count", [0, -1, 1.5, True, "10", None, np.nan, np.inf])
@pytest.mark.parametrize("column", ["scope_rows", "n_rows"])
def test_total_requires_integral_positive_count(select, count, column):
    item = dict(threshold=0.5, accuracy=0.9, cost_total_usd=0.002)
    item[column] = count
    with pytest.raises(ValueError, match="positive integer"):
        select([item])


@pytest.mark.parametrize("select", SELECTORS)
def test_missing_or_disagreeing_denominator(select):
    with pytest.raises(ValueError, match="requires positive integral"):
        select([dict(threshold=0.5, accuracy=0.9, cost_total_usd=0.002)])
    with pytest.raises(ValueError, match="scope_rows and n_rows disagree"):
        select([row(scope_rows=10, n_rows=20)])


@pytest.mark.parametrize("select", SELECTORS)
@pytest.mark.parametrize("extra", [dict(cost_usd=0.02), dict(cost_total_usd=0.2, scope_rows=10)])
def test_conflicting_costs_raise_even_on_ineligible_row(select, extra):
    item = row(**extra)
    item["accuracy"] = 2.0
    with pytest.raises(ValueError, match="inconsistent cost columns"):
        select([item])


@pytest.mark.parametrize("select", SELECTORS)
@pytest.mark.parametrize("cost", [None, np.nan, np.inf, -0.01, True, "0.01"])
def test_invalid_supplied_cost_does_not_fall_back(select, cost):
    assert select([row(cost_usd=cost)])["feasible"] is False


@pytest.mark.parametrize("select", SELECTORS)
def test_conversion_overflow_rejected(select):
    item = row()
    item["cost_mean_usd"] = 1e308
    with pytest.raises(ValueError, match="overflows"):
        select([item])


@pytest.mark.parametrize("select", SELECTORS)
def test_empty_and_zero_cost_boundaries(select):
    assert select([])["feasible"] is False
    item = dict(threshold=0.0, accuracy=1.0, cost_total_usd=0.0, n_rows=1)
    assert select([item])["feasible"] is True


def test_constraints_and_infeasible_regression():
    assert select_threshold_under_budget([row()], 0.1)["threshold"] is None
    assert select_threshold_for_target_accuracy([row()], 0.95)["threshold"] is None
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        select_threshold_for_target_accuracy([row()], 1.0000000000001)


@pytest.mark.parametrize("select", SELECTORS)
def test_roundoff_consistency_and_lower_cost_tie_break(select):
    a = row(cost_usd=0.0002 * (1 + 1e-12))
    b = dict(threshold=0.9, accuracy=0.9, cost_mean_usd=0.0001, cost_usd=0.0001)
    assert select([a, b])["threshold"] == 0.9


@pytest.mark.parametrize("select", SELECTORS)
@pytest.mark.parametrize("unknown_column", ["cost_mean_usd", "cost_usd", "cost_total_usd"])
@pytest.mark.parametrize("as_frame", [False, True])
def test_known_cost_conflicts_raise_before_unknown_exclusion(select, unknown_column, as_frame):
    bad = dict(threshold=0.5, accuracy=0.9, cost_mean_usd=0.0002,
               cost_usd=0.02, cost_total_usd=0.2, scope_rows=10)
    # Each possible unknown column leaves two contradictory, convertible costs.
    if unknown_column == "cost_mean_usd":
        bad["cost_total_usd"] = 0.002
    bad[unknown_column] = None
    good = dict(threshold=0.6, accuracy=0.9, cost_mean_usd=0.0002,
                cost_usd=0.0002, cost_total_usd=0.002, scope_rows=10)
    rows = [bad, good]
    with pytest.raises(ValueError, match="inconsistent cost columns"):
        select(pd.DataFrame(rows) if as_frame else rows)


@pytest.mark.parametrize("select", SELECTORS)
@pytest.mark.parametrize("as_frame", [False, True])
@pytest.mark.parametrize("integer", [int, np.int64])
def test_large_integral_counts_compare_exactly(select, as_frame, integer):
    item = dict(threshold=0.5, accuracy=0.9, cost_total_usd=0.002,
                scope_rows=integer(2**53), n_rows=integer(2**53 + 1))
    rows = pd.DataFrame([item]) if as_frame else [item]
    with pytest.raises(ValueError, match="scope_rows and n_rows disagree"):
        select(rows)
    item["scope_rows"] = item["n_rows"]
    rows = pd.DataFrame([item]) if as_frame else [item]
    assert select(rows)["feasible"] is True


@pytest.mark.parametrize("select", SELECTORS)
def test_record_conversion_preserves_large_int_alongside_float_counts(select):
    rows = [dict(threshold=0.5, accuracy=0.9, cost_total_usd=0.002,
                 scope_rows=2**53, n_rows=2**53 + 1),
            dict(threshold=0.6, accuracy=0.9, cost_total_usd=0.002,
                 scope_rows=10.0, n_rows=10.0)]
    with pytest.raises(ValueError, match="scope_rows and n_rows disagree"):
        select(rows)
