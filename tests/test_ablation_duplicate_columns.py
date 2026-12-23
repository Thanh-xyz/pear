"""Column ambiguity must fail before any offline ablation callback runs."""
from unittest.mock import Mock

import pandas as pd
import pytest

from eval.ablation import (
    run_feature_ablation,
    run_loso_ablation,
    run_train_size_ablation,
)


def _frames():
    train = pd.DataFrame({
        "id": ["t0", "t1", "t2", "t3"],
        "group_id": ["a", "a", "b", "b"],
        "question": ["train zero", "train one", "train two", "train three"],
        "source": ["A", "A", "B", "B"],
        "unused": [1, 2, 3, 4],
    }, index=[8, 3, 7, 2])
    evaluation = pd.DataFrame({
        "id": ["e0", "e1"], "group_id": ["c", "c"],
        "question": ["eval zero", "eval one"], "source": ["C", "C"],
        "unused": [5, 6],
    }, index=[9, 1])
    return train, evaluation


def _run(api, train, evaluation, factory, evaluator, **kwargs):
    if api == "train_size":
        return run_train_size_ablation(
            train, evaluation, factory, evaluator=evaluator, **kwargs,
        )
    if api == "feature":
        return run_feature_ablation(
            train, evaluation, {"base": factory}, evaluator=evaluator, **kwargs,
        )
    return run_loso_ablation(train, factory, evaluator=evaluator, **kwargs)


def _assert_rejected(api, train, evaluation, context, column, **kwargs):
    before = [frame.copy(deep=True) for frame in (train, evaluation)]
    router = Mock()
    factory = Mock(return_value=router)
    evaluator = Mock(return_value={"score": 1.0})
    with pytest.raises(ValueError) as error:
        _run(api, train, evaluation, factory, evaluator, **kwargs)
    assert f"{context} frame has duplicate column names:" in str(error.value)
    assert repr(column) in str(error.value)
    assert factory.call_count == router.fit.call_count == evaluator.call_count == 0
    for frame, original in zip((train, evaluation), before):
        pd.testing.assert_frame_equal(frame, original)


@pytest.mark.parametrize("column", ["id", "group_id", "question", "source", "unused"])
@pytest.mark.parametrize("api, side", [
    ("train_size", "train"), ("train_size", "evaluation"),
    ("feature", "train"), ("feature", "evaluation"), ("loso", "input"),
])
def test_duplicate_columns_rejected_without_callbacks_or_mutation(api, side, column):
    train, evaluation = _frames()
    if side == "evaluation":
        evaluation = pd.concat([evaluation, evaluation[[column]]], axis=1)
    else:
        train = pd.concat([train, train[[column]]], axis=1)
    _assert_rejected(api, train, evaluation, side, column)


@pytest.mark.parametrize("api", ["train_size", "feature", "loso"])
def test_custom_group_name_is_also_checked(api):
    train, evaluation = (frame.rename(columns={"group_id": "family"}) for frame in _frames())
    train = pd.concat([train, train[["family"]]], axis=1)
    _assert_rejected(api, train, evaluation, "input" if api == "loso" else "train",
                     "family", group_col="family")


def test_custom_source_name_is_also_checked():
    train, evaluation = _frames()
    train = train.rename(columns={"source": "origin"})
    train = pd.concat([train, train[["origin"]]], axis=1)
    _assert_rejected("loso", train, evaluation, "input", "origin", source_col="origin")


@pytest.mark.parametrize("api", ["train_size", "feature", "loso"])
def test_unique_legacy_columns_keep_custom_groups_and_whole_group_membership(api):
    train, evaluation = (
        frame.drop(columns=["id", "question"]).rename(columns={"group_id": "family"})
        for frame in _frames()
    )
    before = [frame.copy(deep=True) for frame in (train, evaluation)]
    samples = []
    router = Mock()
    router.fit.side_effect = lambda frame: samples.append(frame.copy(deep=True))
    factory = Mock(return_value=router)

    def evaluate(fitted, held):
        assert fitted is router
        sample = samples[-1]
        assert not set(sample.family) & set(held.family)
        expected = train.loc[train.family.isin(sample.family)]
        pd.testing.assert_frame_equal(sample, expected)
        if api == "loso":
            assert held.source.nunique() == 1
        else:
            pd.testing.assert_frame_equal(held, evaluation)
        return {"score": 1.0}

    evaluator = Mock(side_effect=evaluate)
    result = _run(api, train, evaluation, factory, evaluator, group_col="family")
    expected_calls = {"train_size": 4, "feature": 1, "loso": 2}[api]
    assert len(result) == expected_calls
    assert factory.call_count == router.fit.call_count == evaluator.call_count == expected_calls
    if api == "train_size":
        assert result.n_train_groups.tolist() == [1, 1, 1, 2]
        assert result.n_train_rows.tolist() == [2, 2, 2, 4]
        assert all(set(left.family) <= set(right.family)
                   for left, right in zip(samples, samples[1:]))
    for frame, original in zip((train, evaluation), before):
        pd.testing.assert_frame_equal(frame, original)
