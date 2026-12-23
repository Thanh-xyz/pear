"""AP154: offline content leakage rejection, without editing caller data."""
from copy import deepcopy
from unittest.mock import Mock
import unicodedata

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from eval.feature_ablation import run_embedding_feature_ablation


@pytest.fixture
def inputs():
    train = pd.DataFrame({
        "id": ["train-01", "train-02"],
        "group_id": ["train-a", "train-b"],
        "question": ["Tính 2 + 3?", "Chứng minh x > 0"],
        "source": ["toy", "toy"], "gold": ["1", "2"],
        "split": ["train", "train"],
    }, index=[9, 3])
    evaluation = pd.DataFrame({
        "id": ["eval-01", "eval-02"],
        "group_id": ["eval-a", "eval-b"],
        "question": ["Tính 7 + 3?", "Chứng minh y > 0"],
        "source": ["toy", "unseen"], "gold": ["2", "1"],
        "split": ["eval", "eval"],
    }, index=[3, 9])
    embeddings = {identity: np.array([i, 1.0])
                  for i, identity in enumerate([*train.id, *evaluation.id])}
    return train, evaluation, embeddings


def assert_unchanged(inputs, before):
    for actual, expected in zip(inputs[:2], before[:2]):
        pd.testing.assert_frame_equal(actual, expected)
    assert list(inputs[2]) == list(before[2])
    for identity in inputs[2]:
        np.testing.assert_array_equal(inputs[2][identity], before[2][identity])


@pytest.mark.parametrize("change", ["exact", "whitespace", "nfd", "combined"])
@pytest.mark.parametrize("custom_columns", [False, True])
def test_overlap_rejected_before_fit_and_evaluator(inputs, monkeypatch, change,
                                                  custom_columns):
    train, evaluation, embeddings = inputs
    question = train.loc[3, "question"]
    if change in ("nfd", "combined"):
        question = unicodedata.normalize("NFD", question)
    if change in ("whitespace", "combined"):
        question = " \t" + "\n\u00a0  ".join(question.split()) + "\r\n"
    # Collision is in the second row of BOTH frames; indices overlap but IDs do not.
    evaluation.loc[9, "question"] = question
    kwargs = {}
    if custom_columns:
        columns = {"id": "identity", "group_id": "family", "question": "text",
                   "source": "origin", "gold": "label"}
        train = train.rename(columns=columns)
        evaluation = evaluation.rename(columns=columns)
        kwargs = dict(id_col="identity", group_col="family", question_col="text",
                      source_col="origin")
    inputs = train, evaluation, embeddings
    before = deepcopy(inputs)
    fit_spy = Mock(side_effect=AssertionError("fit must not run"))
    evaluator = Mock(side_effect=AssertionError("evaluator must not run"))
    monkeypatch.setattr(LogisticRegression, "fit", fit_spy)
    with pytest.raises(ValueError, match="question content overlap") as error:
        run_embedding_feature_ablation(
            *inputs, target_col="label" if custom_columns else "gold",
            evaluator=evaluator, **kwargs,
        )
    assert "train ID 'train-02'" in str(error.value)
    assert "evaluation ID 'eval-02'" in str(error.value)
    assert fit_spy.call_count == evaluator.call_count == 0
    assert_unchanged(inputs, before)


@pytest.mark.parametrize("train_question,eval_question", [
    ("Tính 2 + 3?", "Tính 4 + 3?"),
    ("Tính 2 + 3?", "Tính 2 - 3?"),
    ("Tính 2 + 3?", "tính 2 + 3?"),
    ("Tính 2 + 3?", "Tinh 2 + 3?"),
    ("x > 0", "x < 0"),
    ("x² = 4", "x2 = 4"),
])
def test_distinct_math_case_accents_and_compatibility_are_not_merged(
        inputs, monkeypatch, train_question, eval_question):
    train, evaluation, _ = inputs
    train.loc[9, "question"] = train_question
    evaluation.loc[3, "question"] = eval_question
    before = deepcopy(inputs)
    original_fit = LogisticRegression.fit
    fit_spy = Mock(side_effect=lambda self, X, y: original_fit(self, X, y))

    def recording_fit(self, X, y):
        return fit_spy(self, X, y)

    monkeypatch.setattr(LogisticRegression, "fit", recording_fit)
    evaluator = Mock(return_value={})
    result = run_embedding_feature_ablation(*inputs, target_col="gold",
                                           evaluator=evaluator)
    assert len(result.variants) == 3
    assert fit_spy.call_count == evaluator.call_count == 3
    assert_unchanged(inputs, before)
