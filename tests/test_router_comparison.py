"""Synthetic fixtures only; no model calls or official router selection."""
import copy

import numpy as np
import pandas as pd
import pytest

from eval.router_comparison import assemble_router_comparison
from eval.simulate import simulate_router
from src.routers.base import ConstantRouter


@pytest.fixture
def summaries():
    rows = []
    for i in range(3):
        row = dict(id=str(i), source="synthetic", split="val", question="synthetic")
        for tier in ("local", "flash", "pro"):
            row.update({f"correct_{tier}": True, f"cost_usd_{tier}": .1,
                        f"latency_s_{tier}": 1.})
        rows.append(row)
    return {alias: simulate_router(ConstantRouter(i), rows, [.2, .8], measure_overhead=False)[0]
            for i, alias in enumerate(("R1", "R2", "R3"))}


def assemble(summaries):
    return assemble_router_comparison(summaries, expected_routers=["R1", "R2", "R3"])


def test_three_routers_preserve_metrics_and_inputs(summaries):
    before = copy.deepcopy(summaries)
    result = assemble(summaries)
    assert len(result["table"]) == len(result["coverage"]) == 6
    assert result["coverage"].present.all()
    assert result["table"].accuracy.eq(1).all()
    assert result["table"].correct_coverage.eq(1).all()
    assert result["table"].router_overhead_mean_s.isna().all()
    assert result["table"].billed_cost_usd.isna().all()
    assert set(result["unavailable_metrics"]) == {"AUC", "APGR", "CPT"}
    assert "AUC" not in result["table"]
    for alias in before:
        pd.testing.assert_frame_equal(before[alias], summaries[alias])


def test_missing_router_and_unequal_grids_not_intersected(summaries):
    del summaries["R3"]
    summaries["R2"] = summaries["R2"].iloc[:1]
    result = assemble(summaries)
    assert len(result["table"]) == 3
    assert len(result["coverage"]) == 6
    assert result["coverage"].present.sum() == 3
    assert result["missing_routers"] == ["R3"]


def test_missing_telemetry_not_zero(summaries):
    summaries["R1"] = summaries["R1"].drop(columns=["cost_usd", "cost_observed", "cost_missing"])
    result = assemble(summaries)["table"].iloc[0]
    assert pd.isna(result.cost_usd) and pd.isna(result.cost_coverage)
    assert result.metric_unavailable_reasons["cost_usd"]


def test_partial_metrics_remain_separate(summaries):
    frame = summaries["R1"]
    frame["accuracy"] = None
    frame["correct_observed"], frame["correct_missing"] = 2, 1
    result = assemble(summaries)["table"].iloc[0]
    assert pd.isna(result.accuracy) and result.accuracy_observed == 1
    assert result.correct_coverage == pytest.approx(2 / 3)


@pytest.mark.parametrize("field,value", [("split", "train"), ("scope_rows", 4),
    ("ordered_scope_ids_sha256", "a" * 64)])
def test_scope_mismatch(summaries, field, value):
    summaries["R2"].loc[0, field] = value
    with pytest.raises(ValueError, match="different split/scope"):
        assemble(summaries)


def test_duplicate_router_threshold(summaries):
    summaries["R2"] = pd.concat([summaries["R2"], summaries["R2"].iloc[:1]])
    with pytest.raises(ValueError, match="Duplicate"):
        assemble(summaries)


@pytest.mark.parametrize("field,value", [("threshold", np.inf), ("threshold", np.nan),
    ("threshold", True), ("cost_usd", -1), ("cost_usd", np.inf),
    ("model_latency_mean_s", -1), ("accuracy_observed", 1.1),
    ("router_overhead_p95_s", np.inf), ("cost_observed", -1),
    ("tier0_share", 1.1), ("model_latency_missing", 1)])
def test_invalid_telemetry(summaries, field, value):
    summaries["R2"].loc[0, field] = value
    with pytest.raises(ValueError):
        assemble(summaries)


def test_incomplete_strict_metric_rejected(summaries):
    summaries["R2"]["cost_observed"] = 2
    summaries["R2"]["cost_missing"] = 1
    with pytest.raises(ValueError, match="Strict metric"):
        assemble(summaries)


def test_incompatible_semantics(summaries):
    summaries["R2"]["cost_basis"] = "different"
    with pytest.raises(ValueError, match="semantics"):
        assemble(summaries)


@pytest.mark.parametrize("expected", [["R1", "R1"], ["R1"], "R1", []])
def test_explicit_alias_contract(summaries, expected):
    with pytest.raises(ValueError):
        assemble_router_comparison(summaries, expected_routers=expected)


ZERO_OBSERVATION_GROUPS = {
    "correct": (("accuracy",), ("accuracy_observed",)),
    **{prefix: (tuple(f"{prefix}_{stat}_s" for stat in ("mean", "p50", "p95")),
                tuple(f"{prefix}_{stat}_observed_s" for stat in ("mean", "p50", "p95")))
       for prefix in ("model_latency", "router_overhead", "replay_plus_router")},
}


def zero_observations(summaries, prefix):
    frame = summaries["R1"]
    strict, observed = ZERO_OBSERVATION_GROUPS[prefix]
    frame[prefix + "_observed"] = 0
    frame[prefix + "_missing"] = 3
    for field in strict + observed:
        frame[field] = None
    return frame


@pytest.mark.parametrize("prefix,field", [
    (prefix, field) for prefix, (_, fields) in ZERO_OBSERVATION_GROUPS.items()
    for field in fields])
def test_observed_metric_without_observations_rejected(summaries, prefix, field):
    frame = zero_observations(summaries, prefix)
    frame[field] = 1.
    with pytest.raises(ValueError, match=f"Observed metric without observations: {prefix}"):
        assemble(summaries)


@pytest.mark.parametrize("prefix", ZERO_OBSERVATION_GROUPS)
def test_zero_observations_with_null_metrics_is_valid(summaries, prefix):
    zero_observations(summaries, prefix)
    result = assemble(summaries)["table"].iloc[0]
    assert result[prefix + "_coverage"] == 0
    for field in sum(ZERO_OBSERVATION_GROUPS[prefix], ()):
        assert pd.isna(result[field])
    for field in ZERO_OBSERVATION_GROUPS[prefix][1]:
        assert result.metric_unavailable_reasons[field] == "no observations in simulator summary"
