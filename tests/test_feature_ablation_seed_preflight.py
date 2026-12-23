"""Synthetic seed boundary checks; no encoder, external data or model API."""
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline

import eval.feature_ablation as ablation


class RecordingHead(ClassifierMixin, BaseEstimator):
    def __init__(self, random_state=None):
        self.random_state = random_state

    def fit(self, X, y):
        return self


@pytest.fixture
def data():
    train = pd.DataFrame({
        "id": ["01", "02", "03", "04"],
        "group_id": ["a", "b", "c", "d"],
        "question": ["x^2 = 4", "x > 0", "1+1?", "Tính căn 9"],
        "source": ["a", "b", "a", "b"], "gold": ["1", "2", "1", "2"],
    })
    evaluation = pd.DataFrame({
        "id": ["05", "06"], "group_id": ["e", "f"],
        "question": ["x^100 = 0", "Tích phân x"],
        "source": ["unseen", "a"], "gold": ["2", "1"],
    })
    embeddings = {key: np.array([i, -i, 0.25])
                  for i, key in enumerate([*train.id, *evaluation.id])}
    return train, evaluation, embeddings


@pytest.mark.parametrize("seed", [
    -1, 2**32, 2**80, np.int64(-1), np.uint64(2**32),
    True, False, np.bool_(True), np.bool_(False),
    0.0, 42.0, np.float64(42), float("nan"), float("inf"),
    "42", "", None, [42], np.array(42), np.array([1, 2]), 1j,
])
def test_invalid_seed_rejected_before_any_fit_or_evaluator(data, monkeypatch, seed):
    spies = []
    for owner, name in (
        (ablation.StandardScaler, "fit_transform"),
        (ablation.StandardScaler, "fit"),
        (RecordingHead, "fit"),
        (ablation, "clone"),
        (ablation, "extract_question_features"),
    ):
        spy = Mock(side_effect=AssertionError(f"{name} before seed preflight"))
        monkeypatch.setattr(owner, name, spy)
        spies.append(spy)
    evaluator = Mock(side_effect=AssertionError("evaluator before seed preflight"))
    with pytest.raises(ValueError, match="seed"):
        ablation.run_embedding_feature_ablation(
            *data, target_col="gold", evaluator=evaluator,
            head=RecordingHead(), seed=seed,
        )
    for spy in [*spies, evaluator]:
        spy.assert_not_called()


@pytest.mark.parametrize("seed", [
    0, 42, 2**32 - 1, np.int32(0), np.int64(17),
    np.uint32(2**32 - 1), np.uint64(2**32 - 1),
])
def test_valid_seed_normalized_exactly_and_reproducible(data, seed):
    observed = []

    def evaluate(head, X, frame):
        nested = head.get_params(deep=True)["classifier__random_state"]
        assert type(nested) is int
        assert nested == int(seed)
        observed.append(head.predict(X).copy())
        return {"accuracy": float(np.mean(head.predict(X) == frame.gold))}

    # A stochastic nested estimator checks deep random_state propagation too.
    template = Pipeline([("classifier", RandomForestClassifier(
        n_estimators=5, max_depth=2, random_state=999, n_jobs=1,
    ))])
    results = [ablation.run_embedding_feature_ablation(
        *data, target_col="gold", evaluator=evaluate, head=template, seed=seed,
    ) for _ in range(2)]
    first, second = results
    assert len(observed) == 6
    assert template.get_params()["classifier__random_state"] == 999
    for result in results:
        assert type(result.seed) is int
        assert result.seed == int(seed)
        assert result.metrics.seed.tolist() == [int(seed)] * 3
    pd.testing.assert_frame_equal(first.metrics, second.metrics)
    np.testing.assert_array_equal(first.manual_scaler.mean_, second.manual_scaler.mean_)
    for index, name in enumerate(first.variants):
        a, b = first.variants[name], second.variants[name]
        np.testing.assert_array_equal(a.train_features, b.train_features)
        np.testing.assert_array_equal(a.eval_features, b.eval_features)
        np.testing.assert_array_equal(observed[index], observed[index + 3])


def test_evaluator_preflight_still_precedes_other_validation(data):
    with pytest.raises(TypeError, match="evaluator must be callable"):
        ablation.run_embedding_feature_ablation(
            *data, target_col="gold", evaluator=None, seed=-1,
        )
