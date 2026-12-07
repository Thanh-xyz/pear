"""Synthetic dispatch/replay checks; no fitting, model calls or heldout data."""
import numpy as np
import pandas as pd
import pytest

from eval.simulate import simulate_router
from src.labeling import LATENCY_SCOPE
from src.metrics import summarize_observations
from src.routers.base import ConstantRouter, Router


class FixtureRouter(Router):
    def predict_proba(self, questions):
        scores = {"q0": [.8, .1, .9], "q1": [.2, .7, .8], "q2": [.1, .2, .3], "q3": [.7, .6, .3]}
        return np.asarray([scores[question] for question in questions])


@pytest.fixture
def rows():
    result = []
    for index, identifier in enumerate(["z", "a", "x", "b"]):
        row = dict(id=identifier, source="synthetic", split="train", question="q" + str(index))
        for tier, costs, latencies, correct in [
            ("local", [.01, .02, .03, .04], [1, 2, 3, 4], [True, False, False, True]),
            ("flash", [.1, .2, .3, .4], [10, 20, 30, 40], [False, True, True, False]),
            ("pro", [1, 2, 3, 4], [100, 200, 300, 400], [True, True, False, False])]:
            row.update({"cost_usd_" + tier: costs[index], "latency_s_" + tier: latencies[index],
                        "correct_" + tier: correct[index]})
        result.append(row)
    return pd.DataFrame(result).astype(object)


def test_cheapest_eligible_preserves_nonmonotonic_independent_probabilities():
    router = FixtureRouter()
    assert router.route(["q0", "q1", "q2", "q3"], .6) == [0, 1, 2, 0]
    assert router.route(["q0", "q1", "q2", "q3"], 0) == [0, 0, 0, 0]
    assert router.route(["q0", "q1", "q2", "q3"], 1) == [2, 2, 2, 2]
    # Row0 sums to1.8; normalization would change this valid dispatch.
    assert router.predict_proba(["q0"]).sum() == pytest.approx(1.8)


@pytest.mark.parametrize("scores", [[[.1, .2]], [[.1, .2, .3], [.1, .2, .3]],
    [[.1, True, .3]], [[.1, np.bool_(False), .3]], [[.1, "0.2", .3]],
    [[.1, np.nan, .3]], [[.1, np.inf, .3]], [[.1, -.1, .3]], [[.1, 1.1, .3]], [[.1, .2j, .3]]])
def test_invalid_probability_shape_types_or_range_rejected(scores):
    class InvalidRouter(Router):
        def predict_proba(self, questions):
            return scores
    with pytest.raises(ValueError): InvalidRouter().route(["q0"], .5)


@pytest.mark.parametrize("threshold", [True, np.bool_(False), -.1, 1.1, np.nan, np.inf, ".5"])
def test_invalid_threshold_rejected(threshold):
    with pytest.raises(ValueError): FixtureRouter().route(["q0"], threshold)


def test_ties_use_cheapest_and_empty_question_batch_is_supported():
    class Ties(Router):
        def predict_proba(self, questions):
            return np.full((len(questions), 3), .5)
    assert Ties().route(["a", "b"], .5) == [0, 0]
    assert Ties().route([], .5) == []


def test_fixed_pro_remains_pro_at_zero_and_has_no_fake_probabilities():
    for tier in range(3):
        for threshold in [0, .5, 1]:
            assert ConstantRouter(tier).route(["one", "two"], threshold) == [tier, tier]
    with pytest.raises(NotImplementedError): ConstantRouter(2).predict_proba(["one"])
    with pytest.raises(NotImplementedError): ConstantRouter(2).fit([])


@pytest.mark.parametrize("tier", [True, -.1, 3, "2", 1.0])
def test_constant_router_rejects_invalid_tier(tier):
    with pytest.raises(ValueError): ConstantRouter(tier)


def test_replay_matches_hand_computation_and_preserves_input_id_order(rows):
    before = rows.copy(deep=True)
    summary, details = simulate_router(FixtureRouter(), rows, [.6], measure_overhead=False)
    result = summary.iloc[0]
    assert result.scope_rows == 4 and result.accuracy == .75 and result.accuracy_observed == .75
    assert result.cost_usd == pytest.approx(3.25) and result.model_latency_mean_s == 81.25
    assert result.model_latency_p50_s == 12 and result.model_latency_p95_s == pytest.approx(258)
    assert details.id.tolist() == ["z", "a", "x", "b"]
    assert details.tier_index.tolist() == [0, 1, 2, 0]
    assert [result[f"tier{i}_share"] for i in range(3)] == [.5, .25, .25]
    assert pd.isna(result.billed_cost_usd)
    pd.testing.assert_frame_equal(rows, before)


def test_fixed_pro_exactly_matches_shared_b2_replay_without_router_overhead(rows):
    summary, details = simulate_router(ConstantRouter(2), rows, [0, .8], measure_overhead=False)
    direct = summarize_observations(rows[["correct_pro", "cost_usd_pro", "latency_s_pro"]].rename(
        columns={"correct_pro": "correct", "cost_usd_pro": "cost_usd", "latency_s_pro": "latency_s"}))
    for result in summary.to_dict("records"):
        assert result["accuracy"] == direct["accuracy"] == .5
        assert result["cost_usd"] == direct["cost_usd"] == 10
        assert result["model_latency_p50_s"] == direct["latency_p50_s"] == 250
        assert result["model_latency_p95_s"] == direct["latency_p95_s"]
        assert result["model_latency_p95_s"] == pytest.approx(385)
        assert result["tier2_share"] == 1
    assert details.tier.eq("pro").all()


def test_selected_unknown_blocks_full_accuracy_without_dropping_scope(rows):
    rows.loc[2, "correct_pro"] = None
    summary, details = simulate_router(FixtureRouter(), rows, [.6], measure_overhead=False)
    result = summary.iloc[0]
    assert result.status == "INCOMPLETE_SELECTED_CORRECTNESS"
    assert pd.isna(result.accuracy) and result.accuracy_observed == 1
    assert result.scope_rows == len(details) == 4 and result.correct_missing == 1
    assert details.correct.isna().sum() == 1


def test_unselected_unknown_does_not_invalidate_selected_policy(rows):
    rows.loc[0, "correct_local"] = None
    summary, _ = simulate_router(ConstantRouter(2), rows, [.6], measure_overhead=False)
    assert summary.iloc[0].accuracy == .5 and summary.iloc[0].correct_missing == 0


def test_missing_selected_telemetry_retains_subtotals_and_nullable_full_metrics(rows):
    rows.loc[0, "cost_usd_pro"] = None
    rows.loc[1, "latency_s_pro"] = None
    summary, details = simulate_router(ConstantRouter(2), rows, [.5], measure_overhead=False)
    result = summary.iloc[0]
    assert result.accuracy == .5 and pd.isna(result.cost_usd)
    assert result.cost_observed == 3 and result.cost_missing == 1 and result.known_cost_subtotal_usd == 9
    assert result.model_latency_observed == 3 and result.model_latency_missing == 1
    assert all(pd.isna(result[field]) for field in ["model_latency_mean_s", "model_latency_p50_s", "model_latency_p95_s"])
    assert result.model_latency_p50_observed_s == 300 and len(details) == 4


def test_unmeasured_overhead_is_unknown_not_zero(rows, monkeypatch):
    monkeypatch.setattr("eval.simulate.perf_counter", lambda: pytest.fail("Clock must not be used"))
    summary, details = simulate_router(ConstantRouter(2), rows, [.5], measure_overhead=False)
    result = summary.iloc[0]
    assert details.router_overhead_s.isna().all() and details.replay_plus_router_latency_s.isna().all()
    assert result.router_overhead_observed == 0 and result.router_overhead_missing == 4
    assert pd.isna(result.router_overhead_mean_s) and pd.isna(result.replay_plus_router_mean_s)


def test_explicit_legacy_latency_scope_is_unknown_without_losing_correctness(rows):
    # Absent scope fields require a caller-validated, normalized reviewed join.
    rows["latency_scope_pro"] = LATENCY_SCOPE
    rows.loc[0, "latency_scope_pro"] = "legacy_unspecified"
    summary, details = simulate_router(ConstantRouter(2), rows, [.5], measure_overhead=False)
    result = summary.iloc[0]
    assert result.accuracy == .5 and result.model_latency_observed == 3
    assert result.model_latency_missing == 1 and pd.isna(result.model_latency_p95_s)
    assert pd.isna(details.iloc[0].model_latency_s) and len(details) == 4


def test_each_question_has_its_own_measured_overhead_and_quantiles(rows, monkeypatch):
    ticks = iter([0, .1, 10, 10.2, 20, 20.3, 30, 30.4])
    monkeypatch.setattr("eval.simulate.perf_counter", lambda: next(ticks))
    summary, details = simulate_router(FixtureRouter(), rows, [.6])
    result = summary.iloc[0]
    assert details.router_overhead_s.tolist() == pytest.approx([.1, .2, .3, .4])
    assert result.router_overhead_mean_s == pytest.approx(.25)
    assert result.router_overhead_p50_s == pytest.approx(.25)
    assert result.router_overhead_p95_s == pytest.approx(.385)
    assert result.replay_plus_router_mean_s == pytest.approx(81.5)
    assert result.replay_plus_router_p95_s == pytest.approx(258.285)
    assert result.metrics_complete
    with pytest.raises(StopIteration): next(ticks)


def test_lazy_dispatch_iteration_is_included_in_per_question_overhead(rows, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr("eval.simulate.perf_counter", lambda: clock[0])

    class LazyRouter(ConstantRouter):
        def route(self, questions, threshold):
            # Actual work happens when the returned iterator is consumed.
            clock[0] += 5.0
            yield 2

    summary, details = simulate_router(LazyRouter(2), rows.iloc[:1], [.5])
    assert details.iloc[0].router_overhead_s == 5.0
    assert summary.iloc[0].router_overhead_mean_s == 5.0
    assert details.iloc[0].replay_plus_router_latency_s == 105.0


def test_reordered_input_keeps_id_to_tier_join_and_metrics(rows):
    a, details_a = simulate_router(FixtureRouter(), rows, [.6], measure_overhead=False)
    b, details_b = simulate_router(FixtureRouter(), rows.iloc[::-1], [.6], measure_overhead=False)
    assert a.iloc[0].accuracy == b.iloc[0].accuracy and a.iloc[0].cost_usd == b.iloc[0].cost_usd
    assert details_a.set_index("id").tier.to_dict() == details_b.set_index("id").tier.to_dict()
    assert details_b.id.tolist() == rows.iloc[::-1].id.tolist()


@pytest.mark.parametrize("mutation", ["duplicate_id", "mixed_split", "unknown_split", "empty_question", "nonstring_id",
                                      "missing_column", "numeric_correctness", "infinite_cost", "negative_latency"])
def test_invalid_input_scope_or_telemetry_fails_before_router_call(rows, mutation):
    if mutation == "duplicate_id": rows.loc[1, "id"] = rows.loc[0, "id"]
    if mutation == "mixed_split": rows.loc[0, "split"] = "test"
    if mutation == "unknown_split": rows.loc[:, "split"] = "unknown"
    if mutation == "empty_question": rows.loc[0, "question"] = " "
    if mutation == "nonstring_id": rows.loc[0, "id"] = 0
    if mutation == "missing_column": rows = rows.drop(columns="cost_usd_pro")
    if mutation == "numeric_correctness": rows.loc[0, "correct_local"] = 1
    if mutation == "infinite_cost": rows.loc[0, "cost_usd_local"] = np.inf
    if mutation == "negative_latency": rows.loc[0, "latency_s_local"] = -1
    class NotCalled(ConstantRouter):
        def route(self, questions, threshold):
            pytest.fail("Invalid input must be rejected before dispatch")
    with pytest.raises(ValueError): simulate_router(NotCalled(2), rows, [.5])


@pytest.mark.parametrize("route", [[True], [1.0], [3], [], [0, 1], "2"])
def test_invalid_router_dispatch_fails_closed(rows, route):
    class Invalid(ConstantRouter):
        def route(self, questions, threshold):
            return route
    with pytest.raises(ValueError): simulate_router(Invalid(2), rows, [.5], measure_overhead=False)


@pytest.mark.parametrize("grid", [[], [.5, .5], [True], [np.nan], ".5"])
def test_invalid_threshold_grid_rejected(rows, grid):
    with pytest.raises(ValueError): simulate_router(ConstantRouter(2), rows, grid)
