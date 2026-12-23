"""Independent exact-policy oracle and metamorphic synthetic checks."""
import math

import pandas as pd
import pytest

from examples.threshold_grid_completeness_offline import (
    BUDGET_PER_1K, TARGET_ACCURACY, FixtureRouter, build_fixture,
    independent_oracle, reference_thresholds, replay, run_example, select_both,
)
from src.routers.threshold import (
    select_threshold_for_target_accuracy, select_threshold_under_budget,
)


def test_reference_covers_exact_oracle_and_metrics():
    frame = build_fixture()
    oracle = independent_oracle(frame)
    sweep = replay(frame, reference_thresholds(frame))
    assert len(oracle) == sweep.dispatch.nunique() == 5
    for row in sweep.itertuples():
        assert row.accuracy == pytest.approx(oracle[row.dispatch]["accuracy"])
        assert row.cost_mean_usd == pytest.approx(oracle[row.dispatch]["cost_mean_usd"])
    assert set(sweep.dispatch) == set(oracle)
    # Independent objective values, without invoking either selector as oracle.
    budget_candidates = [v for v in oracle.values()
                         if v["cost_mean_usd"] * 1000 <= BUDGET_PER_1K]
    target_candidates = [v for v in oracle.values() if v["accuracy"] >= TARGET_ACCURACY]
    expected_budget = sorted(budget_candidates,
                             key=lambda v: (-v["accuracy"], v["cost_mean_usd"]))[0]
    expected_target = sorted(target_candidates,
                             key=lambda v: (v["cost_mean_usd"], -v["accuracy"]))[0]
    for key, expected in (("budget", expected_budget), ("target", expected_target)):
        actual = select_both(sweep)[key]
        assert actual["feasible"] is True
        for metric in ("accuracy", "cost_mean_usd"):
            assert actual[metric] == pytest.approx(expected[metric])


def test_sparse_witness_and_report_contract():
    result = run_example()
    table = pd.DataFrame(result["table"]).set_index(["grid", "constraint"])
    assert result["label"].startswith("synthetic")
    assert len(result["fixture_sha256"]) == 64
    assert result == run_example()
    assert table.loc[("sparse", "budget"), "policy_count"] == 3
    assert tuple(table.loc[("sparse", "budget"), "dispatch"]) == (2, 0, 1, 0)
    assert tuple(table.loc[("reference", "budget"), "dispatch"]) == (1, 0, 1, 0)
    assert table.loc[("reference", "budget"), "accuracy"] == 1
    assert table.loc[("sparse", "budget"), "accuracy"] == .75
    assert not table.loc[("sparse", "target"), "feasible"]
    assert table.loc[("reference", "target"), "feasible"]
    assert table.loc[("reference", "target"), "cost_mean_usd"] == .002


def test_equality_nextafter_ties_nonmonotone_endpoints_fallback():
    frame = build_fixture()
    router = FixtureRouter(frame)
    grid = reference_thresholds(frame)
    for score in set(frame.filter(like="score_").to_numpy().ravel()):
        assert score in grid
        if score < 1:
            assert math.nextafter(score, math.inf) in grid
    assert min(grid) == 0 and max(grid) == 1
    assert router.route(frame.question, 0) == [0, 0, 0, 0]
    assert router.route(frame.question, .2) == [0, 0, 1, 0]
    assert router.route(frame.question, math.nextafter(.2, math.inf)) == [1, 0, 1, 0]
    # A has no eligible tier at .5 and must fall back to Pro.
    assert router.route(frame.question, .5) == [2, 0, 1, 0]
    assert router.route(frame.question, 1) == [2, 2, 1, 0]
    # Force an exact inter-tier tie; cheapest eligible wins, not highest score.
    tied = frame.copy()
    tied.loc[0, ["score_local", "score_flash"]] = .4
    assert FixtureRouter(tied).route([tied.question.iloc[0]], .4) == [0]
    assert set(replay(tied, reference_thresholds(tied)).dispatch) == set(independent_oracle(tied))


@pytest.mark.parametrize("permuted", [False, True])
def test_redundancy_and_row_order_preserve_policies_and_optima(permuted):
    frame = build_fixture()
    baseline = replay(frame, reference_thresholds(frame))
    if permuted:
        frame = frame.iloc[[2, 0, 3, 1]]
    grid = reference_thresholds(frame)
    extra = replay(frame, grid + grid + [.25, .35, .6, .99])
    assert set(extra.dispatch) == set(baseline.dispatch)
    for constraint in ("budget", "target"):
        a, b = select_both(extra)[constraint], select_both(baseline)[constraint]
        for metric in ("feasible", "accuracy", "cost_mean_usd"):
            assert a[metric] == b[metric]


def test_truly_infeasible_constraints_do_not_mean_missing_grid_policy():
    frame = build_fixture()
    sweep = replay(frame, reference_thresholds(frame))
    assert not select_threshold_under_budget(sweep, .5)["feasible"]
    frame[[f"correct_{t}" for t in ("local", "flash", "pro")]] = False
    sweep = replay(frame, reference_thresholds(frame))
    assert all(v["accuracy"] == 0 for v in independent_oracle(frame).values())
    result = select_threshold_for_target_accuracy(sweep, .1)
    assert not result["feasible"]
    assert result["threshold"] is None and result["accuracy"] is None
