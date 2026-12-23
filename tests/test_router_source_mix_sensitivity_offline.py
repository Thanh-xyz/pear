"""Synthetic-only source composition sensitivity contracts."""
import copy

import pandas as pd
import pytest

from eval.route_error_impact import summarize_route_error_impact
from examples.router_source_mix_sensitivity_offline import (
    SOURCE_MIXES, analyze_source_mix, make_fixture, normalize_weights, run_example,
)


def one_router():
    rows = make_fixture()
    return rows.loc[rows.router == "router_A"].copy()


def test_original_counts_unknowns_and_correctness_are_reported():
    rows = one_router()
    result = analyze_source_mix(rows, SOURCE_MIXES["equal"])
    baseline = summarize_route_error_impact(rows)
    for key, value in baseline["overall"].items():
        assert result["pooled"][key] == value
    assert result["pooled"]["n_total"] == 46
    assert result["pooled"]["n_valid"] == 40
    assert result["pooled"]["unknown_label_count"] == 3
    assert result["pooled"]["unknown_prediction_count"] == 3
    assert result["pooled"]["unknown_excluded"] == 6
    assert result["by_source"]["n_valid"].tolist() == [10, 20, 10]
    assert result["pooled"]["under_route_correctness_coverage"] < 1
    assert result["pooled"]["under_route_rate"] == 18 / 40
    assert result["standardized"]["under_route_rate"] == pytest.approx(1.1 / 3)


def test_equivalent_weights_order_and_no_mutation():
    rows = one_router()
    before = rows.copy(deep=True)
    weights = copy.deepcopy(SOURCE_MIXES["A_heavy"])
    result = analyze_source_mix(rows, weights)
    scaled = analyze_source_mix(rows.iloc[::-1], {s: w * 7 for s, w in weights.items()})
    assert result["standardized"] == pytest.approx(scaled["standardized"])
    assert result["pooled"] == scaled["pooled"]
    pd.testing.assert_frame_equal(result["by_source"], scaled["by_source"])
    pd.testing.assert_frame_equal(rows, before)
    assert weights == SOURCE_MIXES["A_heavy"]


@pytest.mark.parametrize("source", list(SOURCE_MIXES["equal"]))
def test_one_source_matches_its_own_rates_and_coverage(source):
    result = analyze_source_mix(one_router(), {source: 1})
    row = result["by_source"].set_index("source").loc[source]
    for metric, value in result["standardized"].items():
        assert value == pytest.approx(row[metric])


@pytest.mark.parametrize("weights", [{}, {"a": 0}, {"a": -1}, {"a": float("inf")},
                                     {"a": float("nan")}, {"a": True}, {"a": "1"}])
def test_invalid_weights_fail(weights):
    with pytest.raises(ValueError):
        analyze_source_mix(one_router(), weights)


def test_finite_large_weights_are_safe():
    assert normalize_weights({"a": 1e308, "b": 1e308}) == {"a": .5, "b": .5}


@pytest.mark.parametrize("kind", ["absent", "invalid", "empty"])
def test_missing_denominator_is_not_silently_dropped(kind):
    rows = one_router()
    if kind == "absent":
        rows = rows.loc[rows.source != "synthetic_A"]
    elif kind == "invalid":
        rows.loc[rows.source == "synthetic_A", "label"] = None
    else:
        rows = rows.iloc[:0]
    result = analyze_source_mix(rows, SOURCE_MIXES["A_heavy"])
    assert result["status"] == "not_computable"
    assert "synthetic_A" in result["missing_positive_weight_sources"]
    assert all(v is None for v in result["standardized"].values())
    assert result["normalized_weights"]["synthetic_A"] == .8


@pytest.mark.parametrize("kind", ["absent", "unknown_only"])
def test_tiny_positive_weight_support_survives_normalization_underflow(kind):
    rows = one_router()
    if kind == "absent":
        source = "absent"
    else:
        source = "synthetic_B"
        rows.loc[rows.source == source, "label"] = None
    weights = {"synthetic_A": 1e300, source: 1e-300}
    before = rows.copy(deep=True)
    result = analyze_source_mix(rows, weights)
    assert result["normalized_weights"][source] == 0.0
    assert result["missing_positive_weight_sources"] == [source]
    assert result["status"] == "not_computable"
    assert all(value is None for value in result["standardized"].values())
    if kind == "unknown_only":
        counts = result["by_source"].set_index("source").loc[source]
        assert counts["n_total"] > 0
        assert counts["n_valid"] == 0
    pd.testing.assert_frame_equal(rows, before)
    assert weights == {"synthetic_A": 1e300, source: 1e-300}


def test_zero_weight_unsupported_source_does_not_block():
    result = analyze_source_mix(one_router(), {"synthetic_A": 1, "absent": 0})
    assert result["status"] == "ok"
    assert result["standardized"]["under_route_rate"] == .1


def test_fixed_cases_rank_reversal_not_model_improvement():
    rows = make_fixture()
    a = rows.loc[rows.router == "router_A"].reset_index(drop=True)
    b = rows.loc[rows.router == "router_B"].reset_index(drop=True)
    pd.testing.assert_frame_equal(a.drop(columns=["router", "predicted_tier"]),
                                  b.drop(columns=["router", "predicted_tier"]))
    report = run_example()
    def rate(router, mix):
        return report["reports"][router][mix]["standardized"]["under_route_rate"]
    assert rate("router_A", "A_heavy") == pytest.approx(.18)
    assert rate("router_B", "A_heavy") == pytest.approx(.53)
    assert rate("router_A", "B_heavy") == pytest.approx(.60)
    assert rate("router_B", "B_heavy") == pytest.approx(.25)
    assert report["n_unique_cases"] == 46 and report["n_observation_rows"] == 92
    assert report["n_human_reviewed"] == 0
    with pytest.raises(ValueError, match="one router"):
        analyze_source_mix(rows, SOURCE_MIXES["equal"])
