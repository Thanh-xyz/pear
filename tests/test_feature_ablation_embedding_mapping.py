"""Offline ingestion contract: ID -> vector requires an actual Mapping."""
from collections.abc import Mapping
from types import MappingProxyType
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
        self.X_ = X.copy()
        self.y_ = y.copy()
        self.classes_ = np.unique(y)
        return self


class NoTruthMapping(Mapping):
    def __init__(self, values):
        self.values = values

    def __getitem__(self, key):
        return self.values[key]

    def __iter__(self):
        return iter(self.values)

    def __len__(self):
        return len(self.values)

    def __bool__(self):
        raise AssertionError("Mapping truthiness must not be inspected")


@pytest.fixture
def inputs():
    train = pd.DataFrame({
        "id": ["t1", "t2", "t3", "t4"],
        "group_id": ["tg1", "tg2", "tg3", "tg4"],
        "question": ["x + 1 = 3", "x^2 = 25", "2 * 6?", "Prove a > b"],
        "source": ["a", "b", "a", "b"],
        "gold": ["1", "2", "1", "2"],
    })
    evaluation = pd.DataFrame({
        "id": ["e1", "e2"], "group_id": ["eg1", "eg2"],
        "question": ["Integral of sin(x)", "Find the area of a circle"],
        "source": ["unseen", "a"],
    })
    embeddings = {key: np.array([i, -i, 0.25])
                  for i, key in enumerate([*train.id, *evaluation.id])}
    return train, evaluation, embeddings


@pytest.mark.parametrize("factory", [
    lambda: None,
    lambda: [],
    lambda: "t1",
    lambda: np.zeros((6, 3)),
    lambda: [("t1", [1, 2, 3])],
    lambda: iter([("t1", [1, 2, 3])]),
], ids=["none", "list", "string", "ndarray", "pairs-list", "pairs-iterator"])
def test_non_mapping_rejected_before_any_work(inputs, monkeypatch, factory):
    train, evaluation, _ = inputs
    spies = []
    for owner, name in [
        (ablation, "_embedding_rows"),
        (ablation, "extract_question_features"),
        (ablation, "StandardScaler"),
        (ablation.StandardScaler, "fit"),
        (ablation.StandardScaler, "fit_transform"),
        (ablation, "clone"),
        (RecordingHead, "fit"),
    ]:
        spy = Mock(side_effect=AssertionError(f"Unexpected call: {name}"))
        spies.append(spy)
        # All owners, including the original scaler class, were captured above
        # before any patches were installed.
        monkeypatch.setattr(owner, name, spy)
    evaluator = Mock(side_effect=AssertionError("Unexpected evaluator call"))
    with pytest.raises(TypeError, match="embeddings must be a Mapping from IDs to vectors"):
        ablation.run_embedding_feature_ablation(
            train, evaluation, factory(), target_col="gold",
            head=RecordingHead(), evaluator=evaluator,
        )
    for spy in [*spies, evaluator]:
        spy.assert_not_called()


@pytest.mark.parametrize("wrap", [MappingProxyType, NoTruthMapping],
                         ids=["mapping-proxy", "no-truth-mapping"])
def test_mapping_preserves_all_variant_outputs(inputs, wrap):
    train, evaluation, embeddings = inputs

    def run(mapping):
        evaluator = Mock(return_value={"offline_metric": 0.5})
        result = ablation.run_embedding_feature_ablation(
            train, evaluation, mapping, target_col="gold",
            evaluator=evaluator, head=RecordingHead(), seed=17,
        )
        assert evaluator.call_count == 3
        return result

    expected, actual = run(embeddings), run(wrap(embeddings))
    pd.testing.assert_frame_equal(actual.metrics, expected.metrics)
    assert actual.source_vocabulary == expected.source_vocabulary
    assert actual.seed == expected.seed
    np.testing.assert_array_equal(actual.manual_scaler.mean_, expected.manual_scaler.mean_)
    np.testing.assert_array_equal(actual.manual_scaler.scale_, expected.manual_scaler.scale_)
    assert list(actual.variants) == list(expected.variants)
    for name, variant in actual.variants.items():
        baseline = expected.variants[name]
        assert variant.feature_names == baseline.feature_names
        assert variant.diagnostic_only == baseline.diagnostic_only
        assert variant.head.random_state == baseline.head.random_state
        for attribute in ("train_features", "eval_features"):
            np.testing.assert_array_equal(getattr(variant, attribute),
                                          getattr(baseline, attribute))
        np.testing.assert_array_equal(variant.head.X_, baseline.head.X_)
        np.testing.assert_array_equal(variant.head.y_, baseline.head.y_)


@pytest.mark.parametrize("wrap", [MappingProxyType, NoTruthMapping])
def test_empty_mapping_uses_existing_missing_id_validation(inputs, wrap):
    train, evaluation, _ = inputs
    with pytest.raises(ValueError, match="Missing embedding for ID t1"):
        ablation.run_embedding_feature_ablation(
            train, evaluation, wrap({}), target_col="gold",
            evaluator=lambda head, X, frame: {}, head=RecordingHead(),
        )
