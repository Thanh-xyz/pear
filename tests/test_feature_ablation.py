"""Synthetic only: no encoder, external data, API or held-out evaluation."""
import numpy as np
import pandas as pd
import pytest
from sklearn.base import BaseEstimator, ClassifierMixin

from eval.feature_ablation import run_embedding_feature_ablation
from src.features import FEATURE_COLUMNS, extract_question_features


class RecordingHead(ClassifierMixin, BaseEstimator):
    def __init__(self, random_state=None):
        self.random_state = random_state

    def fit(self, X, y):
        self.X_ = X.copy()
        self.y_ = y.copy()
        self.classes_ = np.unique(y)
        return self


@pytest.fixture
def fixture():
    train = pd.DataFrame({
        "id": ["001", "002", "003", "004"],
        "group_id": ["a", "a", "b", "c"],
        "question": ["x^2 = 4", "Chứng minh x > 0", "1+1?", r"Tính \sqrt{9}"],
        "source": ["z", "a", "z", "a"], "gold": ["1", "2", "1", "2"],
    }, index=[9, 2, 8, 1])
    evaluation = pd.DataFrame({
        "id": ["005", "006"], "group_id": ["d", "e"],
        "question": ["x^100 + 99999 = 0", "Tích phân x"],
        "source": ["unseen", "a"], "gold": ["2", "1"],
    }, index=[8, 3])
    embeddings = {key: np.array([i, -i, 0.25])
                  for i, key in enumerate(train.id.tolist() + evaluation.id.tolist())}
    return train, evaluation, embeddings


def run(fixture, **kwargs):
    return run_embedding_feature_ablation(*fixture, target_col="gold",
        evaluator=kwargs.pop("evaluator", lambda head, X, frame: {}), **kwargs)


def test_shared_blocks_head_seed_and_evaluator(fixture):
    train, evaluation, embeddings = fixture
    original_train, original_eval = train.copy(deep=True), evaluation.copy(deep=True)
    seen = []

    def evaluate(head, X, frame):
        pd.testing.assert_frame_equal(frame, original_eval)
        assert head.random_state == 17
        np.testing.assert_array_equal(head.y_, train.gold)
        seen.append(X.copy())
        frame["gold"] = "mutated"
        X[:] = -999
        return {"metric": 0.5, "variant": "spoof", "diagnostic_only": False}

    template = RecordingHead(random_state=999)
    result = run(fixture, head=template, seed=17, evaluator=evaluate)
    base, manual, source = result.variants.values()
    d, m = 3, len(FEATURE_COLUMNS)
    assert result.metrics.n_features.tolist() == [d, d + m, d + m + 2]
    assert result.metrics.diagnostic_only.tolist() == [False, False, True]
    assert result.metrics.variant.tolist() == list(result.variants)
    assert result.metrics.metric.tolist() == [0.5] * 3
    assert len({id(v.head) for v in result.variants.values()}) == 3
    assert not hasattr(template, "X_") and template.random_state == 999
    for variant, observed in zip(result.variants.values(), seen):
        np.testing.assert_array_equal(variant.eval_features, observed)
        np.testing.assert_array_equal(variant.train_features[:, :d],
                                      np.stack([embeddings[key] for key in train.id]))
        assert len(variant.feature_names) == variant.train_features.shape[1]
    np.testing.assert_array_equal(source.eval_features[:, :d + m], manual.eval_features)
    np.testing.assert_array_equal(manual.eval_features[:, :d], base.eval_features)
    np.testing.assert_allclose(result.manual_scaler.mean_,
                              extract_question_features(train.question).mean())
    assert result.source_vocabulary == ("a", "z")
    np.testing.assert_array_equal(source.eval_features[:, -2:], [[0, 0], [1, 0]])
    pd.testing.assert_frame_equal(train, original_train)
    pd.testing.assert_frame_equal(evaluation, original_eval)


def test_eval_labels_never_affect_fit_or_transform(fixture):
    first = run(fixture, head=RecordingHead())
    train, evaluation, embeddings = fixture
    for changed in (evaluation.assign(gold=["arbitrary", None]), evaluation.drop(columns="gold")):
        second = run((train, changed, embeddings), head=RecordingHead())
        for name, variant in first.variants.items():
            other = second.variants[name]
            np.testing.assert_array_equal(variant.head.X_, other.head.X_)
            np.testing.assert_array_equal(variant.head.y_, other.head.y_)
            np.testing.assert_array_equal(variant.eval_features, other.eval_features)
        assert first.source_vocabulary == second.source_vocabulary


def test_default_head_runs_reproducibly(fixture):
    def evaluate(head, X, frame):
        return {"accuracy": float(np.mean(head.predict(X) == frame.gold))}
    first = run(fixture, evaluator=evaluate)
    second = run(fixture, evaluator=evaluate)
    pd.testing.assert_frame_equal(first.metrics, second.metrics)
    for variant in first.variants.values():
        assert variant.head.random_state == 42


@pytest.mark.parametrize("fault", ["group", "train_id", "eval_id", "cross_id",
    "numeric_id", "missing_group", "missing_embedding", "shape", "empty", "matrix",
    "nan", "inf", "complex", "string_vector", "missing_target", "numeric_target"])
def test_invalid_inputs_rejected_before_fit(fixture, fault):
    train, evaluation, embeddings = fixture
    if fault == "group":
        evaluation.loc[8, "group_id"] = "a"
    elif fault == "train_id":
        train.loc[2, "id"] = "001"
    elif fault == "eval_id":
        evaluation.loc[3, "id"] = "005"
    elif fault == "cross_id":
        evaluation.loc[8, "id"] = "001"
    elif fault == "numeric_id":
        train.loc[9, "id"] = 1
    elif fault == "missing_group":
        evaluation.loc[8, "group_id"] = None
    elif fault == "missing_embedding":
        del embeddings["006"]
    elif fault == "missing_target":
        train.loc[9, "gold"] = None
    elif fault == "numeric_target":
        train.loc[9, "gold"] = 1
    else:
        embeddings["006"] = {"shape": [1, 2], "empty": [], "matrix": [[1, 2, 3]],
            "nan": [1, 2, np.nan], "inf": [1, 2, np.inf],
            "complex": [1j, 2, 3], "string_vector": ["1", "2", "3"]}[fault]

    class ForbiddenHead(RecordingHead):
        def fit(self, X, y):
            pytest.fail("Validation must precede fitting")

    with pytest.raises(ValueError):
        run(fixture, head=ForbiddenHead())
