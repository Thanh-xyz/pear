"""Metamorphic, synthetic-only evidence for train-only ablation fitting."""
from copy import deepcopy
import pickle

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from eval.feature_ablation import run_embedding_feature_ablation
from src.features import FEATURE_COLUMNS, extract_question_features


class RecordingLogisticRegression(LogisticRegression):
    """Real sklearn classifier retaining the exact rows/targets passed to fit."""

    def fit(self, X, y, sample_weight=None):
        self.fit_X_ = np.array(X, copy=True)
        self.fit_y_ = np.array(y, copy=True)
        self.fit_calls_ = getattr(self, "fit_calls_", 0) + 1
        return super().fit(X, y, sample_weight=sample_weight)


@pytest.fixture
def isolated_data():
    train = pd.DataFrame({
        "id": [f"train-{i:02}" for i in range(9)],
        "group_id": [f"train-group-{i}" for i in range(9)],
        "question": [f"Bài train {i}: " + "x + " * (i + 1) + "2 = 5?"
                     for i in range(9)],
        "source": ["beta", "alpha", "beta"] * 3,
        "gold": ["1", "2", "3"] * 3,
    }, index=[91, 12, 83, 24, 75, 36, 67, 48, 59])
    evaluation = pd.DataFrame({
        "id": [f"eval-{i:02}" for i in range(4)],
        "group_id": [f"eval-group-{i}" for i in range(4)],
        "question": ["Eval A: tính 8+4?", "Eval B: chứng minh y > 3.",
                     r"Eval C: tính \sqrt{25}.", "Eval D: xác suất bằng 0.5?"],
        "source": ["alpha", "beta", "alpha", "beta"],
        "gold": ["1", "2", "3", "1"],
    }, index=[83, 17, 62, 9])
    # ID markers and seeded random coordinates depend on identity/order, NOT gold.
    rng = np.random.default_rng(135)
    ids = train.id.tolist() + evaluation.id.tolist()
    embeddings = {key: np.r_[i + 1.0, rng.normal(size=3)]
                  for i, key in enumerate(ids)}
    for column in ("id", "group_id", "question"):
        assert set(train[column]).isdisjoint(evaluation[column])
    return train, evaluation, embeddings


def run_checked(train, evaluation, embeddings):
    """Check nonmutation and exact train fit scope on EVERY metamorphic run."""
    original_train, original_eval = train.copy(deep=True), evaluation.copy(deep=True)
    original_mapping = deepcopy(embeddings)
    original_keys = list(embeddings)
    template = RecordingLogisticRegression(max_iter=2000, solver="lbfgs", random_state=999)
    # A fitted template makes unintended reuse/refitting observable, not just params.
    template.fit(np.array([[-1.], [1.], [-2.], [2.]]), ["a", "b", "a", "b"])
    original_template = pickle.dumps(template)

    def evaluate(head, X, frame):
        pd.testing.assert_frame_equal(frame, original_eval)
        return {"accuracy": float(np.mean(head.predict(X) == frame.gold.to_numpy()))}

    result = run_embedding_feature_ablation(
        train, evaluation, embeddings, target_col="gold", evaluator=evaluate,
        head=template, seed=135,
    )
    expected_scaler = StandardScaler().fit(extract_question_features(train.question))
    for attribute in ("mean_", "var_", "scale_", "n_samples_seen_", "n_features_in_"):
        np.testing.assert_array_equal(getattr(result.manual_scaler, attribute),
                                      getattr(expected_scaler, attribute))
    assert result.source_vocabulary == ("alpha", "beta")
    expected_embedding = np.stack([embeddings[key] for key in train.id])
    marker_to_id = {value[0]: key for key, value in embeddings.items()}
    for variant in result.variants.values():
        head = variant.head
        assert isinstance(head, LogisticRegression)
        assert head is not template and head.random_state == 135
        assert head.fit_calls_ == 1
        assert head.n_iter_.max() < head.max_iter
        assert head.fit_X_.shape[0] == len(train) == 9
        assert [marker_to_id[row[0]] for row in head.fit_X_] == train.id.tolist()
        assert set(train.id).isdisjoint(evaluation.id)
        np.testing.assert_array_equal(head.fit_y_, train.gold.to_numpy())
        np.testing.assert_array_equal(head.fit_X_, variant.train_features)
        np.testing.assert_array_equal(variant.train_features[:, :4], expected_embedding)
        np.testing.assert_array_equal(variant.eval_features[:, :4],
                                      np.stack([embeddings[key] for key in evaluation.id]))
    assert len({id(v.head) for v in result.variants.values()}) == 3
    pd.testing.assert_frame_equal(train, original_train)
    pd.testing.assert_frame_equal(evaluation, original_eval)
    assert list(embeddings) == original_keys
    for key in embeddings:
        np.testing.assert_array_equal(embeddings[key], original_mapping[key])
    assert pickle.dumps(template) == original_template
    return result


def assert_same_fit(first, second):
    assert first.source_vocabulary == second.source_vocabulary
    for attribute in ("mean_", "var_", "scale_", "n_samples_seen_", "n_features_in_"):
        np.testing.assert_array_equal(getattr(first.manual_scaler, attribute),
                                      getattr(second.manual_scaler, attribute))
    for name, variant in first.variants.items():
        other = second.variants[name]
        assert variant.feature_names == other.feature_names
        np.testing.assert_array_equal(variant.train_features, other.train_features)
        for attribute in ("coef_", "intercept_", "classes_", "n_iter_", "fit_X_", "fit_y_"):
            np.testing.assert_array_equal(getattr(variant.head, attribute),
                                          getattr(other.head, attribute))


@pytest.mark.parametrize("change", ["permuted_target", "novel_target", "source",
                                     "manual", "combined"])
def test_eval_changes_cannot_change_fitted_state(isolated_data, change):
    train, evaluation, embeddings = isolated_data
    baseline = run_checked(train, evaluation, embeddings)
    changed = evaluation.copy(deep=True)
    if change == "permuted_target":
        changed["gold"] = np.roll(changed.gold.to_numpy(), 1)
    if change in ("novel_target", "combined"):
        changed["gold"] = "eval-only-label"
    if change in ("source", "combined"):
        changed["source"] = [f"eval-only-source-{i}" for i in range(len(changed))]
    if change in ("manual", "combined"):
        changed["question"] = [f"Extreme eval {i}: " + r"\frac{999999}{2} x^9 + " * 2000
                               for i in range(len(changed))]
    result = run_checked(train, changed, embeddings)
    assert_same_fit(baseline, result)
    if change in ("permuted_target", "novel_target"):
        for name, variant in baseline.variants.items():
            other = result.variants[name]
            np.testing.assert_array_equal(variant.eval_features, other.eval_features)
            np.testing.assert_array_equal(variant.head.predict(variant.eval_features),
                                          other.head.predict(other.eval_features))
    if change in ("source", "combined"):
        block = result.variants["embedding_manual_source"].eval_features[:, -2:]
        np.testing.assert_array_equal(block, np.zeros((len(changed), 2)))
        assert not np.array_equal(block, baseline.variants[
            "embedding_manual_source"].eval_features[:, -2:])
    if change in ("manual", "combined"):
        start, end = 4, 4 + len(FEATURE_COLUMNS)
        block = result.variants["embedding_manual"].eval_features[:, start:end]
        expected = baseline.manual_scaler.transform(extract_question_features(changed.question))
        np.testing.assert_array_equal(block, expected)
        assert np.abs(block).max() > 1000
        assert not np.array_equal(block, baseline.variants["embedding_manual"].eval_features[:, start:end])


def test_eval_order_and_mapping_insertion_order_preserve_id_alignment(isolated_data):
    train, evaluation, embeddings = isolated_data
    baseline = run_checked(train, evaluation, embeddings)
    changed_eval = evaluation.iloc[::-1].copy()
    changed_mapping = dict(reversed(list(embeddings.items())))
    result = run_checked(train, changed_eval, changed_mapping)
    assert_same_fit(baseline, result)
    pd.testing.assert_frame_equal(baseline.metrics, result.metrics)
    for name, variant in baseline.variants.items():
        other = result.variants[name]
        expected = pd.Series(variant.head.predict(variant.eval_features), index=evaluation.id)
        actual = pd.Series(other.head.predict(other.eval_features), index=changed_eval.id)
        pd.testing.assert_series_equal(expected.sort_index(), actual.sort_index())
        np.testing.assert_array_equal(variant.eval_features, other.eval_features[::-1])


def test_eval_target_can_change_metric_without_changing_predictions(isolated_data):
    train, evaluation, embeddings = isolated_data
    baseline = run_checked(train, evaluation, embeddings)
    variant = baseline.variants["embedding_only"]
    predicted = variant.head.predict(variant.eval_features)
    matching = run_checked(train, evaluation.assign(gold=predicted), embeddings)
    unknown = run_checked(train, evaluation.assign(gold="not-a-train-class"), embeddings)
    assert_same_fit(baseline, matching)
    assert_same_fit(baseline, unknown)
    assert matching.metrics.set_index("variant").loc["embedding_only", "accuracy"] == 1.0
    assert unknown.metrics.set_index("variant").loc["embedding_only", "accuracy"] == 0.0
