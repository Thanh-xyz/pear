"""Synthetic offline checks for the Week 7 ablations."""
import numpy as np
import pandas as pd
import pytest

from eval.ablation import (
    plot_ablation_figures,
    run_feature_ablation,
    run_loso_ablation,
    run_price_sensitivity_ablation,
    run_tier_count_ablation,
    run_train_size_ablation,
)
import matplotlib.pyplot as plt


SCORES = np.array([
    [0.5, 0.9, 0.9],
    [0.2, 0.5, 0.9],
    [0.1, 0.2, 0.3],
    [0.8, 0.1, 0.9],
])


@pytest.fixture
def rows():
    return pd.DataFrame({
        "question": ["q0", "q1", "q2", "q3"],
        "group_id": ["a", "b", "c", "d"],
        "source": ["ViGSM8K", "ViMathQA", "MATH", "VNHSGE"],
        "correct_local": [True, False, False, True],
        "correct_flash": [False, True, False, False],
        "correct_pro": [True] * 4,
        "cost_local": [0.0] * 4,
        "cost_flash": [3.0] * 4,
        "cost_pro": [4.0] * 4,
    }, index=[30, 10, 20, 0]).astype(object)


class StubRouter:
    def fit(self, train_df):
        assert not hasattr(self, "train")
        self.train = train_df

    def predict_proba(self, questions):
        assert hasattr(self, "train")
        return np.array([SCORES[int(question[1:])] for question in questions])


def test_overlap_rejected_before_fitting_even_for_tiny_subset(rows):
    def forbidden():
        pytest.fail("A leaking split must be rejected before creating a router")

    train = pd.DataFrame({"group_id": ["other", "other2", "d"]})
    with pytest.raises(ValueError, match="overlap"):
        run_train_size_ablation(train, rows, forbidden, fractions=[0.01])
    with pytest.raises(ValueError, match="overlap"):
        run_feature_ablation(train, rows, {"embed_only": forbidden})


def test_group_sampling_is_nested_reproducible_and_keeps_whole_groups(rows):
    train = pd.DataFrame({"family": np.repeat(np.arange(20), np.arange(1, 21))})
    train["question"] = [f"train {i}" for i in range(len(train))]
    held = rows.rename(columns={"group_id": "family"})
    samples = []

    def evaluate(router, evaluation):
        pd.testing.assert_frame_equal(evaluation, held)
        groups = set(router.train.family)
        pd.testing.assert_frame_equal(router.train, train.loc[train.family.isin(groups)])
        samples.append(groups)
        return {"local_auc": 0.8, "apgr": None if len(groups) == 2 else 0.4, "cpt_80": None}

    def curve(seed):
        return run_train_size_ablation(train, held, StubRouter, seed=seed,
                                       group_col="family", evaluator=evaluate)

    first = curve(42)
    pd.testing.assert_frame_equal(first, curve(42))
    assert samples[:4] == samples[4:]
    assert samples[0] < samples[1] < samples[2] < samples[3]
    assert first.fraction.tolist() == [0.1, 0.25, 0.5, 1.0]
    assert first.n_train_groups.tolist() == [2, 5, 10, 20]
    assert first.n_train_rows.is_monotonic_increasing
    assert first.n_train_rows.iloc[-1] == len(train)
    assert first.apgr.tolist() == [None, 0.4, 0.4, 0.4]
    assert first.cpt_80.tolist() == [None] * 4
    curve(7)
    assert samples[0] != samples[8]


def test_default_evaluator_and_feature_diagnostics(rows):
    train = rows.assign(group_id="train", question=lambda frame: "train " + frame.question)
    variants = {name: StubRouter for name in ("embed_only", "embed_plus_manual", "embed_plus_SOURCE_diagnostic")}
    result = run_feature_ablation(train, rows, variants)
    assert result.variant.tolist() == list(variants)
    assert result.diagnostic_only.tolist() == [False, False, True]
    assert result.local_auc.tolist() == [1.0] * 3
    assert result.pro_auc.tolist() == [None] * 3
    assert result.apgr.notna().all()
    assert result.cpt_80.tolist() == [7 / 16] * 3
    rows.loc[30, "cost_local"] = None
    small = run_train_size_ablation(train, rows, StubRouter, fractions=[0.01])
    assert small.n_train_groups.tolist() == [1]
    assert small.apgr.iloc[0] is None and small.cpt_80.iloc[0] is None


def test_feature_evaluator_receives_each_fresh_variant(rows):
    train = rows.assign(group_id="train", question=lambda frame: "train " + frame.question)

    def evaluate(router, evaluation):
        pd.testing.assert_frame_equal(router.train, train)
        pd.testing.assert_frame_equal(evaluation, rows)
        router.train["group_id"] = "changed"
        evaluation["source"] = "changed"
        return {"custom_metric": 0.75, "diagnostic_only": False}

    result = run_feature_ablation(train, rows, {"source": StubRouter, "base": StubRouter}, evaluator=evaluate)
    assert result.custom_metric.tolist() == [0.75, 0.75]
    assert result.diagnostic_only.tolist() == [True, False]
    assert train.group_id.eq("train").all() and rows.source.nunique() == 4


def test_tier_count_masking_ties_fallback_and_savings(rows):
    reviewed = rows.rename(columns=lambda name: name.replace("cost_", "cost_usd_"))
    before = SCORES.copy()
    result = run_tier_count_ablation(reviewed, SCORES, thresholds=[0, 0.5, 1])
    three, two, comparison = result["three_tier"], result["two_tier"], result["comparison"]
    assert three.pct_local.tolist() == [100, 50, 0]
    assert two.pct_local.tolist() == [0, 0, 0]
    assert three.pct_flash.tolist() == [0, 25, 0]
    assert two.pct_flash.tolist() == [100, 50, 0]
    assert three.pct_pro.tolist() == [0, 25, 100]
    assert two.pct_pro.tolist() == [0, 50, 100]
    assert three.accuracy.tolist() == [0.5, 1, 1]
    assert two.accuracy.tolist() == [0.25, 0.75, 1]
    assert three.total_cost_usd.tolist() == [0, 7, 16]
    assert two.total_cost_usd.tolist() == [12, 14, 16]
    assert comparison.threshold.tolist() == [0, 0.5, 1]
    assert comparison.local_cost_savings_usd.tolist() == [12, 7, 0]
    assert comparison.local_cost_savings_pct.tolist() == [100, 50, 0]
    np.testing.assert_array_equal(before, SCORES)


@pytest.mark.parametrize("tier, affected", [("local", "three_tier"), ("flash", "two_tier")])
def test_unknown_cost_only_blocks_selected_policy_and_comparison(rows, tier, affected):
    rows.loc[30, f"cost_{tier}"] = None
    result = run_tier_count_ablation(rows, SCORES, thresholds=[0.5, 1])
    other = "two_tier" if affected == "three_tier" else "three_tier"
    assert result[affected].total_cost_usd.tolist() == [None, 16]
    assert result[other].total_cost_usd.notna().all()
    assert result["comparison"].local_cost_savings_usd.tolist() == [None, 0]
    assert result["comparison"].local_cost_savings_pct.tolist() == [None, 0]


def test_missing_correctness_and_zero_denominator_are_undefined(rows):
    rows.loc[30, "correct_local"] = pd.NA
    rows["cost_flash"] = 0.0
    result = run_tier_count_ablation(rows, SCORES, thresholds=[0, 1])
    assert result["three_tier"].accuracy.tolist() == [None, 1]
    assert result["comparison"].local_cost_savings_usd.tolist() == [0, 0]
    assert result["comparison"].local_cost_savings_pct.tolist() == [None, 0]


def test_loso_keeps_all_sources_and_drops_rows_of_shared_groups(rows):
    extra = rows.iloc[[0, 1, 1]].assign(group_id="shared")
    extra["question"] = ["extra0", "extra1", "extra2"]
    merged = pd.concat([rows, extra], ignore_index=True)

    def evaluate(router, evaluation):
        assert evaluation.source.nunique() == 1
        assert set(router.train.source).isdisjoint(evaluation.source)
        assert set(router.train.group_id).isdisjoint(evaluation.group_id)
        return {"local_auc": None, "apgr": 0.25}

    result = run_loso_ablation(merged, StubRouter, evaluator=evaluate).set_index("held_out_source")
    assert set(result.index) == set(rows.source)
    assert result.n_eval.sum() == len(merged)
    assert result.n_overlap_dropped.to_dict() == {"ViGSM8K": 2, "ViMathQA": 1, "MATH": 0, "VNHSGE": 0}
    assert (result.n_train + result.n_eval + result.n_overlap_dropped).eq(len(merged)).all()
    assert result.apgr.eq(0.25).all()


def test_price_drop_switches_cheapest_feasible_route_without_mutation(rows):
    frame = rows.assign(correct_local=False, correct_flash=True)
    before = frame.copy()
    scores = np.tile([0.1, 0.6, 0.8], (len(frame), 1))
    result = run_price_sensitivity_ablation(frame, scores, pro_price_multipliers=[1, 0.5],
                                            thresholds=[0.9, 0.7, 0.5, 0])
    assert result.optimal_tau.tolist() == [0.5, 0.7]
    assert result.achieved_accuracy.tolist() == [1, 1]
    assert result.total_cost_usd.tolist() == [12, 8]
    assert result.b2_cost_usd.tolist() == [16, 8]
    assert result.cost_ratio_vs_b2.tolist() == [0.75, 1]
    assert result.pct_local.tolist() == [0, 0]
    assert result.pct_flash.tolist() == [100, 0]
    assert result.pct_pro.tolist() == [0, 100]
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("unknown", ["cost_pro", "cost_local", "correct_pro", "infeasible"])
def test_price_unknown_or_infeasible_is_not_an_optimum(rows, unknown):
    if unknown != "infeasible":
        rows.loc[30, unknown] = None
    thresholds = [0] if unknown == "infeasible" else [0.5, 1]
    result = run_price_sensitivity_ablation(rows, SCORES, thresholds=thresholds)
    assert result.pro_price_multiplier.tolist() == [1, 0.5, 0.25]
    assert result.b2_cost_usd.tolist() == ([None] * 3 if unknown == "cost_pro" else [16, 8, 4])
    for column in ("optimal_tau", "achieved_accuracy", "total_cost_usd", "cost_ratio_vs_b2",
                   "pct_local", "pct_flash", "pct_pro"):
        assert result[column].tolist() == [None] * 3


@pytest.mark.parametrize("multiplier", [0, -1, np.nan, np.inf, True])
def test_rejects_invalid_multiplier(rows, multiplier):
    with pytest.raises(ValueError, match="multipliers"):
        run_price_sensitivity_ablation(rows, SCORES, pro_price_multipliers=[multiplier])


def test_rejects_invalid_groups_scores_and_grid(rows):
    with pytest.raises(ValueError, match="group_id"):
        run_loso_ablation(rows.assign(group_id=None), StubRouter)
    with pytest.raises(ValueError, match="training groups"):
        run_loso_ablation(rows.assign(group_id="shared"), StubRouter)
    with pytest.raises(ValueError, match="shape"):
        run_tier_count_ablation(rows, SCORES[:, :2])
    with pytest.raises(ValueError, match="probabilities"):
        run_price_sensitivity_ablation(rows, SCORES * np.nan)
    with pytest.raises(ValueError, match="unique"):
        run_tier_count_ablation(rows, SCORES, thresholds=[0, 0])


def test_agg_plots_valid_pngs_and_closes_its_own_figures(tmp_path, rows):
    results = {
        "train_size": run_train_size_ablation(
            rows.assign(group_id="train", question=lambda frame: "train " + frame.question),
            rows, StubRouter),
        "tier_count": run_tier_count_ablation(rows, SCORES)["comparison"],
        "loso": run_loso_ablation(rows, StubRouter),
        "price_sensitivity": run_price_sensitivity_ablation(rows, SCORES),
    }
    before = plt.get_fignums()
    paths = plot_ablation_figures(results, tmp_path / "figures")
    assert plt.get_backend().lower() == "agg"
    assert set(paths) == set(results)
    for name, path in paths.items():
        assert path == tmp_path / "figures" / f"{name}_ablation.png"
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        assert plt.imread(path).size > 0
    single = plot_ablation_figures({"comparison": results["tier_count"]}, tmp_path / "single")
    assert set(single) == {"tier_count"}
    assert plt.get_fignums() == before


def test_price_sensitivity_exact_boundary_tolerance():
    """Regression test for A-F01: 19/53 == 0.95 * (20/53) must remain feasible."""
    n = 53
    df = pd.DataFrame({
        "correct_local": [True] * 19 + [False] * (n - 19),
        "correct_flash": [False] * n,
        "correct_pro": [True] * 20 + [False] * (n - 20),
        "cost_local": [0.01] * n,
        "cost_flash": [0.5] * n,
        "cost_pro": [1.0] * n,
    })
    scores = np.tile([0.5, 0.25, 0.75], (n, 1))
    res_single = run_price_sensitivity_ablation(df, scores, pro_price_multipliers=[1.0], thresholds=[0.5])
    assert res_single.optimal_tau.iloc[0] == pytest.approx(0.5)
    assert res_single.total_cost_usd.iloc[0] == pytest.approx(0.53)

    res_default = run_price_sensitivity_ablation(df, scores, pro_price_multipliers=[1.0])
    assert res_default.total_cost_usd.iloc[0] == pytest.approx(0.53)


def test_price_sensitivity_tie_break_tolerates_float_drift():
    """Regression test for A-F02: 0.3 vs 0.1+0.2 (0.30000000000000004) ties on cost and favors higher accuracy."""
    df = pd.DataFrame({
        "correct_local": [True, False],
        "correct_flash": [False, False],
        "correct_pro": [True, True],
        "cost_local": [0.15, 0.15],
        "cost_flash": [0.5, 0.5],
        "cost_pro": [0.1, 0.2],
    })
    scores = np.tile([0.5, 0.25, 0.75], (2, 1))
    res = run_price_sensitivity_ablation(
        df, scores, pro_price_multipliers=[1.0], target_accuracy_ratio=0.5, thresholds=[0.5, 1.0]
    )
    assert res.optimal_tau.iloc[0] == pytest.approx(1.0)
    assert res.achieved_accuracy.iloc[0] == pytest.approx(1.0)


def test_literal_unknown_cost_is_treated_as_missing_not_crash(rows):
    """Regression test for A-F03: literal 'unknown' cost yields None instead of ValueError."""
    rows.loc[30, "cost_local"] = "unknown"
    result = run_tier_count_ablation(rows, SCORES, thresholds=[0.5, 1.0])
    assert result["three_tier"].total_cost_usd.tolist() == [None, 16]
    assert result["two_tier"].total_cost_usd.notna().all()
    assert result["comparison"].local_cost_savings_usd.tolist() == [None, 0]


def test_plot_ablation_handles_missing_x_axis_values_cleanly(tmp_path):
    """Regression test for A-F04: None/NaN/pd.NA on X axis do not raise TypeError."""
    results = {
        "loso": pd.DataFrame({
            "held_out_source": ["A", None, np.nan, "B"],
            "local_auc": [0.8, 0.7, 0.6, 0.9],
        }),
        "price_sensitivity": pd.DataFrame({
            "pro_price_multiplier": [0.25, pd.NA, 1.0],
            "optimal_tau": [0.8, 0.6, 0.5],
        }, dtype=object),
    }
    before = plt.get_fignums()
    paths = plot_ablation_figures(results, tmp_path / "missing_x")
    assert set(paths) == {"loso", "price_sensitivity"}
    for path in paths.values():
        assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert plt.get_fignums() == before


def test_price_sensitivity_accepts_fraction_multiplier(rows):
    """Regression test for A-F05: Fraction(1, 2) converts cleanly to float without UFuncTypeError."""
    from fractions import Fraction

    res = run_price_sensitivity_ablation(
        rows, SCORES, pro_price_multipliers=[Fraction(1, 2)], thresholds=[0.5, 1.0]
    )
    assert res.pro_price_multiplier.iloc[0] == pytest.approx(0.5)
    assert res.b2_cost_usd.iloc[0] == pytest.approx(8.0)
