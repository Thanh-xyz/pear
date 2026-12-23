"""Synthetic-only references; never access the proxy or held-out data."""
import json

import numpy as np
import pandas as pd
import pytest

from eval.simulation_reconciliation import reconcile_simulation_execution as reconcile


def row(identity="001", **updates):
    return dict(dict(id=identity, config_name="router@threshold=.5", group="g",
                     split="val", mode="full", tier="local", correct=True,
                     cost_usd=.02, latency_value=1, latency_unit="s",
                     latency_kind="modeled", latency_scope="model_only"), **updates)


def test_hand_calculated_synthetic_reordered_fixture():
    sim = [row(), row("002", correct=None), row("003"), row("sim-only")]
    actual = [row("003", latency_kind="observed_wall_clock"),
              row("002", cost_usd=None),
              row(tier="flash", correct=False, cost_usd=.04,
                  latency_value=1500, latency_unit="ms"), row("exec-only")]
    result = reconcile(pd.DataFrame(sim), actual)
    assert result == reconcile(list(reversed(sim)), list(reversed(actual)))
    assert result["n_paired"] == 3
    assert result["simulation_only"][0]["id"] == "sim-only"
    assert result["execution_only"][0]["id"] == "exec-only"
    m = result["metrics"]
    assert m["tier"]["n_mismatch"] == 1
    assert m["correct"]["n_eligible_pairs"] == 2
    assert m["correct"]["mean_delta"] == -.5
    assert m["cost_usd"]["n_eligible_pairs"] == 2
    assert m["cost_usd"]["mean_delta"] == pytest.approx(.01)
    assert m["latency"]["n_eligible_pairs"] == 2
    assert m["latency"]["mean_delta_s"] == .25
    assert "latency_incompatible" in result["records"][2]["reasons"]
    assert result["records"][1]["correct_mismatch"] is None
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("field,value", [
    ("id", 1), ("id", ""), ("config_name", None), ("group", ""),
    ("mode", None), ("split", None), ("correct", 1), ("correct", "false"),
    ("cost_usd", -1), ("cost_usd", np.inf), ("cost_usd", True),
    ("latency_value", -1), ("latency_unit", "us"),
    ("latency_kind", "unknown"), ("latency_scope", None),
    ("error", True), ("answer_text", 42), ("tier", 0)])
def test_invalid_unmatched_rejected(field, value):
    with pytest.raises(ValueError):
        reconcile([row(**{field: value})], [])


@pytest.mark.parametrize("side", [0, 1])
def test_duplicate_rejected(side):
    inputs = [[row()], [row()]]
    inputs[side].append(row())
    with pytest.raises(ValueError, match="duplicate"):
        reconcile(*inputs)


@pytest.mark.parametrize("field", ["group", "split", "mode"])
def test_provenance_conflict(field):
    with pytest.raises(ValueError, match="conflicting"):
        reconcile([row()], [row(**{field: "different"})])


def test_config_not_inferred_and_same_id_in_multiple_configs():
    a, b = row(), row(config_name="other")
    result = reconcile([a, b], [b])
    assert result["n_paired"] == 1
    assert result["simulation_only"] == [{"id": "001", "config_name": a["config_name"]}]
    assert result["by_config"][a["config_name"]]["correct"]["mean_delta"] is None


def test_errors_unknowns_zero_and_latency_scope():
    result = reconcile([row(correct=pd.NA, cost_usd=np.nan)],
                       [row(error="timeout", correct=False, cost_usd=0,
                            latency_scope="end_to_end")])
    assert result["metrics"]["correct"]["n_eligible_pairs"] == 0
    assert result["metrics"]["cost_usd"]["mean_delta"] is None
    assert result["metrics"]["latency"]["mean_delta_s"] is None
    assert reconcile([row(cost_usd=0)], [row(cost_usd=0)])["metrics"]["cost_usd"]["mean_delta"] == 0
    assert reconcile([row()], [row(answer_text="")])["metrics"]["correct"]["mean_delta"] is None


def test_missing_latency_and_empty_input():
    missing = row(latency_value=None, latency_unit=None, latency_kind=None, latency_scope=None)
    result = reconcile([missing], [row()])
    assert result["records"][0]["latency_delta_s"] is None
    empty = reconcile([], [])
    assert empty["n_paired"] == 0
    assert empty["metrics"]["correct"]["coverage_of_paired"] is None
    json.dumps(empty, allow_nan=False)


def test_latency_strata_are_not_pooled():
    modeled = row()
    observed = row("002", latency_kind="observed_wall_clock")
    result = reconcile([modeled, observed], [modeled, observed])
    assert result["metrics"]["latency"]["n_eligible_pairs"] == 2
    assert result["metrics"]["latency"]["mean_delta_s"] is None
    assert len(result["metrics"]["latency"]["strata"]) == 2
