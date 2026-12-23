"""Exact ID preflight, independent of question/group guards; synthetic only."""
from unittest.mock import Mock

import pandas as pd
import pytest

from eval.ablation import (
    run_feature_ablation, run_loso_ablation, run_train_size_ablation,
)


@pytest.fixture
def frames():
    return tuple(pd.DataFrame({
        "id": [f"{side}{i}" for i in range(20)],
        "question": [f"{side} question {i}" for i in range(20)],
        "group_id": [f"{side} group {i}" for i in range(20)],
        "source": [side] * 20,
    }, index=[7] * 20) for side in ("train", "eval"))


def invoke(path, train, evaluation, factory, evaluator):
    if path == "size":
        return run_train_size_ablation(train, evaluation, factory,
                                       fractions=[0.01, 1], evaluator=evaluator)
    if path == "feature":
        return run_feature_ablation(train, evaluation, {"base": factory}, evaluator=evaluator)
    return run_loso_ablation(pd.concat([train, evaluation]), factory, evaluator=evaluator)


def rejected(path, train, evaluation, message):
    before = [frame.copy(deep=True) for frame in (train, evaluation)]
    router, evaluator = Mock(), Mock(return_value={"score": 1})
    factory = Mock(return_value=router)
    with pytest.raises(ValueError, match=message):
        invoke(path, train, evaluation, factory, evaluator)
    assert (factory.call_count, router.fit.call_count, evaluator.call_count) == (0, 0, 0)
    for actual, original in zip((train, evaluation), before):
        pd.testing.assert_frame_equal(actual, original)


@pytest.mark.parametrize("path", ["size", "feature", "loso"])
@pytest.mark.parametrize("collision", ["train", "eval", "cross"])
def test_duplicate_ids_even_with_distinct_questions_and_groups(frames, path, collision):
    train, evaluation = frames
    if collision == "cross":
        evaluation.iloc[-1, evaluation.columns.get_loc("id")] = train.id.iloc[-1]
    else:
        frame = train if collision == "train" else evaluation
        frame.iloc[-1, frame.columns.get_loc("id")] = frame.id.iloc[0]
    rejected(path, train, evaluation, "Duplicate ID|ID overlap")


@pytest.mark.parametrize("path", ["size", "feature", "loso"])
@pytest.mark.parametrize("side", [0, 1])
@pytest.mark.parametrize("bad", [None, pd.NA, float("nan"), "", " \t", 123, 1.0, True])
def test_invalid_ids_fail_without_coercion(frames, path, side, bad):
    frame = frames[side]
    frame.iloc[-1, frame.columns.get_loc("id")] = bad
    rejected(path, *frames, "id must contain nonempty strings")


@pytest.mark.parametrize("path", ["size", "feature"])
@pytest.mark.parametrize("side", [0, 1])
def test_one_sided_id_column_rejected(frames, path, side):
    inputs = list(frames)
    inputs[side] = inputs[side].drop(columns="id")
    rejected(path, *inputs, "Both train/evaluation must supply id")


@pytest.mark.parametrize("path", ["size", "feature", "loso"])
def test_valid_ids_preserve_legacy_rows_groups_results(frames, path):
    train, evaluation = frames
    train.iloc[0, train.columns.get_loc("id")] = "001"
    evaluation.iloc[0, evaluation.columns.get_loc("id")] = "1"
    captures = []

    def evaluate(router, held):
        captures.append((router.fit.call_args.args[0].copy(), held.copy()))
        return {"score": 0.75}

    factory = Mock(side_effect=lambda: Mock())
    result = invoke(path, train, evaluation, factory, evaluate)
    count = len(captures)
    assert count == (1 if path == "feature" else 2)
    legacy = invoke(path, train.drop(columns="id"), evaluation.drop(columns="id"),
                    factory, evaluate)
    pd.testing.assert_frame_equal(result, legacy)
    for original, without_id in zip(captures[:count], captures[count:]):
        for actual, expected in zip(original, without_id):
            pd.testing.assert_frame_equal(actual.drop(columns="id"), expected)
    assert factory.call_count == count * 2


def test_loso_rejects_duplicates_even_if_group_purge_would_hide_them(frames):
    train, evaluation = frames
    train.iloc[-1, train.columns.get_loc("id")] = evaluation.id.iloc[-1]
    train.iloc[-1, train.columns.get_loc("group_id")] = evaluation.group_id.iloc[-1]
    rejected("loso", train, evaluation, "Duplicate ID")
