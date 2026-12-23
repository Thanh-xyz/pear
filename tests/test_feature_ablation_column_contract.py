"""Synthetic schema/alias contract; no encoder, dataset or live calls."""
from copy import deepcopy
from itertools import permutations
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from sklearn.base import BaseEstimator, ClassifierMixin

from eval.feature_ablation import run_embedding_feature_ablation


ROLES = {
    "id_col": "id", "group_col": "group_id", "question_col": "question",
    "source_col": "source", "target_col": "gold",
}


class RecordingHead(ClassifierMixin, BaseEstimator):
    def fit(self, X, y):
        self.X_ = X.copy()
        self.y_ = y.copy()
        return self


@pytest.fixture
def data():
    train = pd.DataFrame({
        "id": ["001", "002", "003", "004"],
        "group_id": ["a", "b", "c", "d"],
        "question": ["x^2 = 4", "X > 0", "1+1?", r"Tính \sqrt{9}"],
        "source": ["beta", "alpha", "beta", "alpha"],
        "gold": ["1", "2", "1", "2"],
    }, index=[9, 2, 8, 1])
    evaluation = pd.DataFrame({
        "id": ["005", "006"], "group_id": ["e", "f"],
        "question": ["x^100 = 0", "Tích phân x"],
        "source": ["unseen", "alpha"], "gold": ["2", "1"],
    }, index=[8, 3])
    embeddings = {key: np.array([i, -i, 0.25])
                  for i, key in enumerate([*train.id, *evaluation.id])}
    return train, evaluation, embeddings


def reject_without_side_effects(data, monkeypatch, roles, fragments):
    train, evaluation, embeddings = data
    before_train, before_eval = train.copy(deep=True), evaluation.copy(deep=True)
    before_embeddings = deepcopy(embeddings)
    fit = Mock(side_effect=AssertionError("classifier fit before schema validation"))
    scaler_fit = Mock(side_effect=AssertionError("scaler fit before schema validation"))
    evaluate = Mock(side_effect=AssertionError("evaluator before schema validation"))
    monkeypatch.setattr(RecordingHead, "fit", fit)
    monkeypatch.setattr("eval.feature_ablation.StandardScaler.fit", scaler_fit)
    with pytest.raises(ValueError) as error:
        run_embedding_feature_ablation(
            train, evaluation, embeddings, head=RecordingHead(), evaluator=evaluate,
            **roles,
        )
    for fragment in fragments:
        assert fragment in str(error.value)
    fit.assert_not_called()
    scaler_fit.assert_not_called()
    evaluate.assert_not_called()
    pd.testing.assert_frame_equal(train, before_train)
    pd.testing.assert_frame_equal(evaluation, before_eval)
    assert list(embeddings) == list(before_embeddings)
    for key in embeddings:
        np.testing.assert_array_equal(embeddings[key], before_embeddings[key])


def test_target_as_source_leakage_witness(data, monkeypatch):
    train, evaluation, _ = data
    # Old configuration one-hot encodes targets for BOTH train and evaluation.
    vocabulary = tuple(sorted(set(train.gold)))
    for frame in (train, evaluation):
        leaked = np.array([[float(label == known) for known in vocabulary]
                           for label in frame.gold])
        np.testing.assert_array_equal(np.array(vocabulary)[leaked.argmax(axis=1)], frame.gold)
    reject_without_side_effects(
        data, monkeypatch, {**ROLES, "source_col": "gold"},
        ["source_col", "target_col", "gold"],
    )


@pytest.mark.parametrize("left,right", list(permutations(ROLES, 2)))
def test_all_role_aliases_rejected(data, monkeypatch, left, right):
    reject_without_side_effects(
        data, monkeypatch, {**ROLES, left: ROLES[right]}, [left, right],
    )


@pytest.mark.parametrize("role", list(ROLES))
@pytest.mark.parametrize("invalid", [None, "", " \t\n", 1, True, [], {}, ("column",)])
def test_role_names_must_be_nonblank_strings(data, monkeypatch, role, invalid):
    reject_without_side_effects(data, monkeypatch, {**ROLES, role: invalid}, [role])


@pytest.mark.parametrize("side,context", [(0, "train"), (1, "eval")])
@pytest.mark.parametrize("column", [*ROLES.values(), "unused"])
def test_duplicate_columns_rejected_even_if_unused(data, monkeypatch, side, context, column):
    frames = list(data)
    frame = frames[side].copy(deep=True)
    if column == "unused":
        frame[column] = "metadata"
    frames[side] = pd.concat([frame, frame[[column]]], axis=1)
    reject_without_side_effects(tuple(frames), monkeypatch, ROLES,
                                [context, "duplicate", column])


@pytest.mark.parametrize("eval_target", ["present", "changed", "missing"])
def test_custom_names_eval_target_independence_and_nonmutation(data, eval_target):
    # Literal valid names are preserved, not silently stripped/canonicalized.
    rename = {name: f" custom {name} " for name in ROLES.values()}
    roles = {role: rename[name] for role, name in ROLES.items()}
    train, evaluation, embeddings = data
    train, evaluation = train.rename(columns=rename), evaluation.rename(columns=rename)
    original_train, original_eval = train.copy(deep=True), evaluation.copy(deep=True)
    original_embeddings = deepcopy(embeddings)
    template = RecordingHead()

    def run(frame):
        seen = []

        def evaluate(head, X, supplied):
            pd.testing.assert_frame_equal(supplied, frame)
            seen.append(X.copy())
            supplied[roles["target_col"]] = "evaluator mutation"
            X[:] = -999
            return {}

        result = run_embedding_feature_ablation(
            train, frame, embeddings, head=template, evaluator=evaluate, **roles,
        )
        assert len(seen) == 3
        for variant, observed in zip(result.variants.values(), seen):
            np.testing.assert_array_equal(variant.eval_features, observed)
        return result

    baseline = run(evaluation)
    changed = evaluation.copy(deep=True)
    if eval_target == "changed":
        changed[roles["target_col"]] = [None, "arbitrary label"]
    elif eval_target == "missing":
        changed = changed.drop(columns=roles["target_col"])
    before_changed = changed.copy(deep=True)
    result = run(changed)
    assert baseline.source_vocabulary == result.source_vocabulary == ("alpha", "beta")
    for name, variant in baseline.variants.items():
        other = result.variants[name]
        np.testing.assert_array_equal(variant.head.X_, other.head.X_)
        np.testing.assert_array_equal(variant.head.y_, other.head.y_)
        np.testing.assert_array_equal(variant.eval_features, other.eval_features)
    assert not hasattr(template, "X_")
    pd.testing.assert_frame_equal(train, original_train)
    pd.testing.assert_frame_equal(evaluation, original_eval)
    pd.testing.assert_frame_equal(changed, before_changed)
    for key in embeddings:
        np.testing.assert_array_equal(embeddings[key], original_embeddings[key])
