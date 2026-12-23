"""Synthetic-only evaluator entry contract; no encoder, API or held-out data."""
from copy import deepcopy
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from sklearn.base import BaseEstimator, ClassifierMixin

import eval.feature_ablation as ablation


class RecordingHead(ClassifierMixin, BaseEstimator):
    def __init__(self, random_state=None):
        self.random_state = random_state

    def fit(self, X, y):
        self.y_ = y.copy()
        return self


class NoTruth:
    def __bool__(self):
        raise AssertionError("evaluator must not be truth-tested")


class FalseyEvaluator:
    def __init__(self, callback):
        self.callback = callback

    def __bool__(self):
        return False

    def __call__(self, *args):
        return self.callback(*args)


class NoTruthEvaluator(NoTruth, FalseyEvaluator):
    pass


@pytest.fixture
def data():
    train = pd.DataFrame({
        "id": ["001", "002", "003", "004"],
        "group_id": ["a", "b", "c", "d"],
        "question": ["x^2 = 4", "x > 0", "1+1?", "Tính căn 9"],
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


def assert_inputs_unchanged(data, before):
    for actual, expected in zip(data[:2], before[:2]):
        pd.testing.assert_frame_equal(actual, expected)
    assert list(data[2]) == list(before[2])
    for key in data[2]:
        np.testing.assert_array_equal(data[2][key], before[2][key])


@pytest.mark.parametrize("evaluator", [
    None, False, True, 0, 1, "", "evaluate", [], {}, object(), NoTruth(),
    np.array([1, 2]), pd.Series([1, 2]),
], ids=["none", "false", "true", "zero", "one", "empty-string", "name",
        "list", "mapping", "object", "bool-raises", "array", "series"])
def test_noncallable_rejected_before_any_work(data, monkeypatch, evaluator):
    before = deepcopy(data)
    spies = []
    for owner, name in (
        (ablation, "_validate_column_contract"),
        (ablation, "_embedding_rows"),
        (ablation, "extract_question_features"),
        (ablation, "clone"),
        (ablation.StandardScaler, "fit_transform"),
        (ablation.StandardScaler, "fit"),
        (RecordingHead, "fit"),
    ):
        spy = Mock(side_effect=AssertionError(f"{name} before evaluator validation"))
        monkeypatch.setattr(owner, name, spy)
        spies.append(spy)
    with pytest.raises(TypeError, match="^evaluator must be callable$"):
        ablation.run_embedding_feature_ablation(
            *data, target_col="gold", evaluator=evaluator, head=RecordingHead(),
        )
    for spy in spies:
        spy.assert_not_called()
    assert_inputs_unchanged(data, before)


@pytest.mark.parametrize("wrapper", [lambda callback: callback,
                                     FalseyEvaluator, NoTruthEvaluator],
                         ids=["function", "falsey-callable", "bool-raises-callable"])
def test_callable_runs_three_variants_without_truth_test(data, wrapper):
    before = deepcopy(data)
    calls = []

    def evaluate(head, X, frame):
        assert head.random_state == 17
        np.testing.assert_array_equal(head.y_, before[0].gold)
        pd.testing.assert_frame_equal(frame, before[1])
        calls.append((head, X.copy()))
        # Neither callback edits nor spoofed identity may leak into the result.
        X[:] = -999
        frame["gold"] = "changed"
        return {"score": 0.5, "variant": "spoof", "diagnostic_only": False}

    result = ablation.run_embedding_feature_ablation(
        *data, target_col="gold", evaluator=wrapper(evaluate),
        head=RecordingHead(random_state=999), seed=17,
    )
    names = ["embedding_only", "embedding_manual", "embedding_manual_source"]
    assert len(calls) == 3
    assert list(result.variants) == names
    assert result.metrics.columns.tolist() == [
        "score", "variant", "diagnostic_only", "n_features", "n_train", "n_eval", "seed",
    ]
    assert result.metrics.variant.tolist() == names
    assert result.metrics.score.tolist() == [0.5] * 3
    assert result.metrics.diagnostic_only.tolist() == [False, False, True]
    assert result.metrics.n_train.tolist() == [4] * 3
    assert result.metrics.n_eval.tolist() == [2] * 3
    assert result.metrics.seed.tolist() == [17] * 3
    for index, (variant, (head, X)) in enumerate(zip(result.variants.values(), calls)):
        assert variant.head is head
        assert variant.diagnostic_only is (index == 2)
        np.testing.assert_array_equal(variant.eval_features, X)
    assert_inputs_unchanged(data, before)
