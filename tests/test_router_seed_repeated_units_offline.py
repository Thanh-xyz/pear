import pandas as pd
import pytest

from examples.router_seed_repeated_units_offline import analyze, make_fixture, estimand_table


def test_locked_counts_and_estimands():
    result = analyze(make_fixture())
    s = result["summary"]
    assert [s[k] for k in ("n_unique_questions", "n_unique_groups", "n_seeds", "n_prediction_rows")] == [6, 3, 3, 18]
    assert s["mean_route_error_rate_across_seeds"] == pytest.approx(5 / 18)
    assert s["mean_under_route_rate_across_seeds"] == pytest.approx(4 / 18)
    assert s["fraction_questions_ever_under_route"] == pytest.approx(4 / 6)
    assert s["fraction_questions_ever_route_error"] == pytest.approx(5 / 6)
    assert [r["n_under_route"] for r in result["per_seed"]] == [1, 1, 2]
    assert [r["n_over_route"] for r in result["per_seed"]] == [1, 0, 0]
    assert all(r["review_status"] == "not_reviewed" for r in result["per_question"])
    assert len(estimand_table(result)) == 2


@pytest.mark.parametrize("whole_seed", [False, True])
def test_duplicate_key_rejected(whole_seed):
    f = make_fixture()
    duplicate = f[f.seed == 11] if whole_seed else f.iloc[:1]
    with pytest.raises(ValueError, match="Duplicate key"):
        analyze(pd.concat([f, duplicate]))


def test_identical_new_seed_changes_only_replication_not_question_universe():
    f = make_fixture()
    before = analyze(f)["summary"]
    after = analyze(pd.concat([f, f[f.seed == 11].assign(seed=53)]))["summary"]
    assert [after[k] for k in ("n_unique_questions", "n_unique_groups", "n_seeds", "n_prediction_rows")] == [6, 3, 4, 24]
    assert after["fraction_questions_ever_under_route"] == before["fraction_questions_ever_under_route"]
    assert after["mean_route_error_rate_across_seeds"] == pytest.approx(7 / 24)


def test_permutation_and_nonmutation():
    f = make_fixture()
    copy = f.copy(deep=True)
    assert analyze(f) == analyze(f.sample(frac=1, random_state=523))
    pd.testing.assert_frame_equal(f, copy)


@pytest.mark.parametrize("column,value", [("group_id", "changed"), ("label", 1),
                                           ("predicted_tier", None), ("label", 3),
                                           ("answer_correct", None), ("seed", True), ("id", "")])
def test_invalid_or_inconsistent_panel(column, value):
    f = make_fixture().astype(object)
    f.loc[0, column] = value
    with pytest.raises(ValueError):
        analyze(f)


def test_missing_id_and_empty_rejected():
    with pytest.raises(ValueError, match="same evaluation IDs"):
        analyze(make_fixture().iloc[1:])
    with pytest.raises(ValueError, match="nonempty"):
        analyze([])


def test_answer_correctness_is_not_routing_exactness():
    f = make_fixture()
    f["answer_correct"] = True
    s = analyze(f)["summary"]
    assert s["mean_answer_error_rate_across_seeds"] == 0
    assert s["mean_route_error_rate_across_seeds"] == pytest.approx(5 / 18)
