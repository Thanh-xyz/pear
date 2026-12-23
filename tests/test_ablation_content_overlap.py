"""Offline preflight contracts for the generic ablation APIs (not AP154)."""
from unittest.mock import Mock
import unicodedata

import numpy as np
import pandas as pd
import pytest

from eval.ablation import (
    run_feature_ablation, run_loso_ablation, run_train_size_ablation,
)


def invoke(path, train, evaluation, factory, evaluator):
    if path == "size":
        return run_train_size_ablation(train, evaluation, factory,
                                       fractions=[0.01], seed=42, evaluator=evaluator)
    if path == "feature":
        return run_feature_ablation(train, evaluation, {"base": factory}, evaluator=evaluator)
    return run_loso_ablation(pd.concat([train, evaluation]), factory, evaluator=evaluator)


@pytest.fixture
def frames():
    train = pd.DataFrame({
        "id": [f"t{i}" for i in range(20)],
        "group_id": [f"g{i}" for i in range(20)],
        "question": [f"Tính {i} + 3?" for i in range(20)],
        "source": ["A"] * 20,
    }, index=[7] * 20)
    evaluation = pd.DataFrame({"id": ["e"], "group_id": ["held"],
                               "question": ["Tính 99 + 3?"], "source": ["B"]}, index=[7])
    return train, evaluation


@pytest.mark.parametrize("path", ["size", "feature", "loso"])
@pytest.mark.parametrize("mode", ["exact", "nfd", "whitespace"])
def test_content_collision_before_any_factory_fit_or_evaluate(frames, path, mode):
    train, evaluation = frames
    # Deliberately outside the tiny seeded subset, and ID/group/index independent.
    selected = np.random.default_rng(42).permutation(train.group_id.unique())[:1]
    assert train.group_id.iloc[-1] not in selected
    question = train.question.iloc[-1]
    if mode == "nfd":
        question = unicodedata.normalize("NFD", question)
    if mode == "whitespace":
        question = "\t " + "\n\u00a0".join(question.split()) + "\r\n"
    evaluation["question"] = question
    before = [frame.copy(deep=True) for frame in frames]
    router, evaluator = Mock(), Mock(return_value={"score": 1})
    factory = Mock(return_value=router)
    with pytest.raises(ValueError, match="question content overlap"):
        invoke(path, train, evaluation, factory, evaluator)
    factory.assert_not_called()
    router.fit.assert_not_called()
    evaluator.assert_not_called()
    for actual, original in zip(frames, before):
        pd.testing.assert_frame_equal(actual, original)


@pytest.mark.parametrize("path", ["size", "feature", "loso"])
@pytest.mark.parametrize("left,right", [
    ("Tính 2 + 3?", "Tính 7 + 3?"),
    ("x < 2", "x > 2"), ("x^2", "x²"),
    ("X + 1", "x + 1"), ("tính 1", "tinh 1"),
])
def test_math_case_and_accents_are_preserved(frames, path, left, right):
    train, evaluation = frames
    train["question"] = left
    evaluation["question"] = right
    router, evaluator = Mock(), Mock(return_value={"score": 1})
    invoke(path, train, evaluation, lambda: router, evaluator)
    assert router.fit.call_count == (2 if path == "loso" else 1)


@pytest.mark.parametrize("path", ["size", "feature", "loso"])
def test_both_without_question_remain_legacy_compatible(frames, path):
    train, evaluation = [frame.drop(columns="question") for frame in frames]
    invoke(path, train, evaluation, Mock, lambda *_: {"score": 1})


@pytest.mark.parametrize("missing_side", [0, 1])
@pytest.mark.parametrize("path", ["size", "feature"])
def test_one_sided_question_is_rejected(frames, path, missing_side):
    inputs = list(frames)
    inputs[missing_side] = inputs[missing_side].drop(columns="question")
    factory = Mock()
    with pytest.raises(ValueError, match="Both train/evaluation"):
        invoke(path, *inputs, factory, Mock())
    factory.assert_not_called()


@pytest.mark.parametrize("bad", [None, pd.NA, "", " \t", 123])
@pytest.mark.parametrize("path", ["size", "feature", "loso"])
def test_invalid_content_fails_closed(frames, path, bad):
    train, evaluation = frames
    evaluation["question"] = bad
    factory = Mock()
    with pytest.raises(ValueError, match="nonempty strings"):
        invoke(path, train, evaluation, factory, Mock())
    factory.assert_not_called()


def test_loso_preflights_later_folds_before_any_fit():
    frame = pd.DataFrame({"source": ["A", "B", "C"],
                          "group_id": ["a", "b", "c"],
                          "question": ["unique", "duplicate", "duplicate"]})
    factory, evaluator = Mock(), Mock()
    with pytest.raises(ValueError, match="question content overlap"):
        run_loso_ablation(frame, factory, evaluator=evaluator)
    factory.assert_not_called()
    evaluator.assert_not_called()


def test_loso_checks_content_after_existing_group_purge():
    frame = pd.DataFrame({"source": ["A", "B", "C"],
                          "group_id": ["shared", "shared", "c"],
                          "question": ["duplicate", "duplicate", "unique"]})
    before = frame.copy(deep=True)
    result = run_loso_ablation(frame, Mock, evaluator=lambda *_: {"score": 1})
    assert result.n_overlap_dropped.tolist() == [1, 1, 0]
    pd.testing.assert_frame_equal(frame, before)
