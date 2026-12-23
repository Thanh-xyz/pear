import pandas as pd
import pytest
from sklearn.tree import DecisionTreeClassifier

from examples.ablation_group_weighting_offline import (
    build_fixture, duplicate_observation, fit_predict, run_example, summarize,
    validate_scope,
)


def test_fixture_disjoint_and_fit_train_only(monkeypatch):
    train, evaluation = build_fixture()
    validate_scope(train, evaluation)
    original_fit = DecisionTreeClassifier.fit
    calls = []

    def spy(self, X, y, *args, **kwargs):
        feature = X.columns[0]
        pd.testing.assert_frame_equal(X, train[[feature]])
        pd.testing.assert_series_equal(y, train.target)
        calls.append(feature)
        return original_fit(self, X, y, *args, **kwargs)

    monkeypatch.setattr(DecisionTreeClassifier, "fit", spy)
    predictions, fits = fit_predict(train, evaluation)
    assert calls == ["x", "z"]
    assert len(fits) == 2
    assert all(f["n_train_rows"] == 12 for f in fits)
    # Metamorphic perturbation never invokes fit or predict again.
    summarize(duplicate_observation(predictions))
    assert calls == ["x", "z"]


def test_estimands_and_paired_delta_on_same_predictions():
    train, evaluation = build_fixture()
    predictions, _ = fit_predict(train, evaluation)
    result = summarize(predictions)
    assert result["group_sizes"] == {"large": 8, "small-a": 2, "small-b": 2}
    x, z = result["metrics"]
    assert (x["n_rows"], x["n_groups"]) == (12, 3)
    assert x["row_weighted_accuracy"] == pytest.approx(2/3)
    assert z["row_weighted_accuracy"] == pytest.approx(1/3)
    assert x["equal_group_accuracy"] == pytest.approx(1/3)
    assert z["equal_group_accuracy"] == pytest.approx(2/3)
    delta = result["paired_deltas"][0]
    assert delta["row_weighted_accuracy_delta"] == pytest.approx(-1/3)
    assert delta["equal_group_accuracy_delta"] == pytest.approx(1/3)


def test_locked_duplication_changes_only_row_estimand():
    train, evaluation = build_fixture()
    predictions, _ = fit_predict(train, evaluation)
    duplicated = duplicate_observation(predictions)
    assert duplicated.id.is_unique
    pd.testing.assert_frame_equal(duplicated.iloc[:12], predictions)
    for row in duplicated.iloc[12:].itertuples(index=False):
        source = predictions.loc[predictions.group_id.eq("small-a")].iloc[0]
        assert (row.group_id, row.target, row.x_only, row.z_only) == tuple(
            source[["group_id", "target", "x_only", "z_only"]])
    before, after = summarize(predictions), summarize(duplicated)
    assert after["n_rows"] == 20 and after["n_groups"] == 3
    for old, new in zip(before["metrics"], after["metrics"], strict=True):
        assert old["equal_group_accuracy"] == new["equal_group_accuracy"]
        assert old["row_weighted_accuracy"] != new["row_weighted_accuracy"]
    assert after["metrics"][0]["row_weighted_accuracy"] == pytest.approx(.4)
    assert after["metrics"][1]["row_weighted_accuracy"] == pytest.approx(.6)
    assert after["paired_deltas"][0]["row_weighted_accuracy_delta"] == pytest.approx(.2)
    assert after["paired_deltas"][0]["equal_group_accuracy_delta"] == pytest.approx(1/3)


@pytest.mark.parametrize("column", ["id", "group_id", "question"])
def test_scope_rejects_overlap(column):
    train, evaluation = build_fixture()
    evaluation.loc[0, column] = train.loc[0, column]
    with pytest.raises(ValueError, match="overlap"):
        validate_scope(train, evaluation)


def test_reproducible_artifacts(tmp_path):
    first = run_example(tmp_path)
    assert first == run_example()
    assert pd.read_csv(tmp_path / "predictions.csv").shape == (12, 5)
    assert (tmp_path / "original_paired_deltas.csv").exists()
    assert (tmp_path / "duplicated_paired_deltas.csv").exists()
    assert first["api_usage"] is None and first["cost_usd"] is None


def test_missing_prediction_is_not_scored_as_error():
    train, evaluation = build_fixture()
    predictions, _ = fit_predict(train, evaluation)
    predictions.loc[0, "x_only"] = None
    with pytest.raises(ValueError, match="Missing"):
        summarize(predictions)
