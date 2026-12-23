"""Synthetic-only outcome diagnostics; no real held-out evaluation."""
import copy

import numpy as np
import pandas as pd
import pytest

from eval.error_analysis import classify_route_error, summarize_route_errors
from eval.route_error_impact import summarize_route_error_impact


def test_observed_outcomes_nonmonotonic_and_unknown_are_separate():
    rows = [
        {"id": "001", "source": "A", "predicted_tier": 0, "label": 2,
         "correct_local": True, "correct_pro": False},
        {"source": "A", "predicted_tier": 1, "label": 2, "correct_flash": False,
         "correct_pro": False},
        {"predicted_tier": 0, "label": 1, "correct_flash": True},
        {"predicted_tier": 0, "label": 2, "correct_local": True},
        {"predicted_tier": 0, "label": 2, "correct_local": True, "correct_pro": True},
    ]
    before = copy.deepcopy(rows)
    result = summarize_route_error_impact(rows)
    s = result["overall"]
    assert (s["under_route_correct"], s["under_route_wrong"], s["under_route_unknown"]) == (3, 1, 1)
    assert s["under_route_correctness_coverage"] == 4 / 5
    assert s["under_route_nonmonotonic_confirmed"] == 1
    assert s["under_route_correct_reference_coverage"] == 2 / 3
    assert s["under_route_nonmonotonic_rate_among_reference_known"] == 1 / 2
    assert set(result["by_source"]["source"]) == {"A", "<missing>"}
    assert rows == before and rows[0]["id"] == "001"


@pytest.mark.parametrize("pred", [0, 1, 2])
@pytest.mark.parametrize("label", [0, 1, 2, 3])
def test_all_label_pairs_and_accounting(pred, label):
    s = summarize_route_error_impact([{"predicted_tier": pred, "label": label,
                                      "correct_local": True, "correct_flash": False,
                                      "correct_pro": np.bool_(True)}])["overall"]
    route = classify_route_error(pred, label)
    assert s[route] == s["n_valid"] == 1
    for name in ("exact", "under_route", "over_route", "unsolvable_label3"):
        assert sum(s[f"{name}_{outcome}"] for outcome in ("correct", "wrong", "unknown")) == s[name]


@pytest.mark.parametrize("value", [None, pd.NA, np.nan, "true", "false", 0, 1, [], {}])
def test_nonboolean_correctness_never_inferred(value):
    s = summarize_route_error_impact([{"predicted_tier": 0, "label": 2,
                                      "correct_local": value, "correct_pro": True}])["overall"]
    assert s["under_route_unknown"] == 1
    assert s["under_route_correctness_coverage"] == 0


def test_partial_costs_signed_delta_and_stratified_denominators():
    rows = [
        {"predicted_tier": 2, "label": 0, "cost_pro": 1, "cost_local": 3},
        {"predicted_tier": 1, "label": 0, "cost_flash": 5, "cost_local": 2},
        {"predicted_tier": 2, "label": 1, "cost_pro": None, "cost_flash": 1},
        {"predicted_tier": 0, "label": None},
        {"predicted_tier": "0", "label": 2},
        {"predicted_tier": 0, "label": "2"},
    ]
    result = summarize_route_error_impact(pd.DataFrame(rows))
    s = result["overall"]
    assert (s["n_total"], s["n_valid"], s["unknown_excluded"]) == (6, 3, 3)
    assert s["known_wasted_cost_usd"] == 3
    assert s["known_net_cost_delta_usd"] == 1
    assert s["over_route_wasted_cost_usd"] is None
    assert s["over_route_net_cost_delta_usd"] is None
    assert s["over_route_cost_coverage"] == 2 / 3
    assert s["over_route_unknown"] == 3
    for name in ("by_source", "by_label", "by_source_label"):
        table = result[name]
        for metric in ("n_total", "n_valid", "unknown_excluded", "over_route", "under_route"):
            assert table[metric].sum() == s[metric]
    assert "<unknown>" in set(result["by_label"]["label"])
    baseline = summarize_route_errors(pd.DataFrame(rows).to_dict("records"))["overall"]
    for key, value in baseline.items():
        assert s[key] == value


def test_complete_costs_include_negative_delta_without_negative_waste():
    s = summarize_route_error_impact([{"predicted_tier": 2, "label": 0,
                                      "cost_pro": 1, "cost_local": 3}])["overall"]
    assert s["over_route_wasted_cost_usd"] == 0
    assert s["over_route_net_cost_delta_usd"] == -2
    assert s["over_route_cost_coverage"] == 1


def test_empty_table_and_custom_columns():
    result = summarize_route_error_impact(pd.DataFrame())
    s = result["overall"]
    assert s["n_total"] == s["n_valid"] == 0
    assert s["under_route_correct_rate"] is None
    assert s["under_route_correctness_coverage"] is None
    assert s["over_route_cost_coverage"] is None
    assert s["over_route_wasted_cost_usd"] is None
    for key in ("by_source", "by_label", "by_source_label"):
        assert result[key].empty and "n_valid" in result[key].columns
    result = summarize_route_error_impact(
        [{"p": 0, "l": 1, "origin": pd.NA, "correct_local": np.bool_(False)}],
        pred_col="p", label_col="l", source_col="origin")
    assert result["overall"]["under_route_wrong"] == 1
    assert result["by_source"].iloc[0]["source"] == "<missing>"
