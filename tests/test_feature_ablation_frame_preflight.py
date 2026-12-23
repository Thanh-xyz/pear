"""Synthetic frame-container contract; no data files, encoder or API."""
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
        return self


class FrameSubclass(pd.DataFrame):
    @property
    def _constructor(self):
        return FrameSubclass


class UntouchedFrame(FrameSubclass):
    """A valid peer must not be inspected before both type checks finish."""
    def __getattribute__(self, name):
        if name in ("columns", "empty", "copy"):
            raise AssertionError(f"frame.{name} accessed before type preflight")
        return super().__getattribute__(name)


class FakeFrame:
    @property
    def columns(self):
        raise AssertionError("fake columns accessed")

    @property
    def empty(self):
        raise AssertionError("fake empty accessed")

    @property
    def copy(self):
        raise AssertionError("fake copy accessed")

    def __array__(self, *args, **kwargs):
        raise AssertionError("fake frame coerced")


@pytest.fixture
def data():
    train = pd.DataFrame({
        "id": ["01", "02", "03", "04"],
        "group_id": ["a", "b", "c", "d"],
        "question": ["x^2 = 4", "x > 0", "1+1?", "Tính căn 9"],
        "source": ["b", "a", "b", "a"], "gold": ["1", "2", "1", "2"],
    })
    evaluation = pd.DataFrame({
        "id": ["05", "06"], "group_id": ["e", "f"],
        "question": ["x^100 = 0", "Tích phân x"],
        "source": ["unseen", "a"], "gold": ["2", "1"],
    })
    embeddings = {key: np.array([i, -i, 0.25])
                  for i, key in enumerate([*train.id, *evaluation.id])}
    return train, evaluation, embeddings


@pytest.mark.parametrize("side", ["train_df", "eval_df"])
@pytest.mark.parametrize("factory", [
    lambda: None,
    lambda: [{"id": "01"}],
    lambda: {"id": ["01"]},
    lambda: pd.Series(["01"], name="id"),
    lambda: np.array([["01"]]),
    FakeFrame,
], ids=["none", "records", "column_dict", "series", "ndarray", "fake_frame"])
def test_invalid_frame_precedes_all_frame_access_and_work(data, monkeypatch, side, factory):
    spies = []
    for owner, name in (
        (ablation, "extract_question_features"),
        (ablation.StandardScaler, "fit"),
        (ablation.StandardScaler, "fit_transform"),
        (ablation, "clone"),
        (RecordingHead, "fit"),
    ):
        spy = Mock(side_effect=AssertionError(f"{name} before frame preflight"))
        monkeypatch.setattr(owner, name, spy)
        spies.append(spy)
    evaluator = Mock(side_effect=AssertionError("evaluator before frame preflight"))
    train, evaluation, embeddings = data
    frames = [UntouchedFrame(train), UntouchedFrame(evaluation)]
    frames[0 if side == "train_df" else 1] = factory()
    with pytest.raises(TypeError, match=rf"^{side} must be a pandas DataFrame$"):
        ablation.run_embedding_feature_ablation(
            *frames, embeddings, target_col="gold", evaluator=evaluator,
            head=RecordingHead(),
        )
    for spy in [*spies, evaluator]:
        spy.assert_not_called()


def test_both_invalid_frames_report_train_first():
    with pytest.raises(TypeError, match="^train_df must be a pandas DataFrame$"):
        ablation.run_embedding_feature_ablation(
            FakeFrame(), FakeFrame(), {}, target_col="gold", evaluator=lambda *args: {},
        )


@pytest.mark.parametrize("subclass_sides", [(True, False), (False, True), (True, True)])
@pytest.mark.parametrize("eval_target", [True, False])
def test_dataframe_subclasses_preserve_all_variant_outputs(data, subclass_sides, eval_target):
    train, evaluation, embeddings = data
    if not eval_target:
        evaluation = evaluation.drop(columns="gold")

    def run(a, b):
        return ablation.run_embedding_feature_ablation(
            a, b, embeddings, target_col="gold", evaluator=lambda *args: {"metric": 0.5},
            head=RecordingHead(), seed=17,
        )

    baseline = run(train, evaluation)
    frames = [FrameSubclass(frame) if use_subclass else frame
              for frame, use_subclass in zip((train, evaluation), subclass_sides)]
    result = run(*frames)
    pd.testing.assert_frame_equal(result.metrics, baseline.metrics)
    assert list(result.variants) == [
        "embedding_only", "embedding_manual", "embedding_manual_source",
    ]
    assert result.metrics.n_train.tolist() == [4] * 3
    assert result.metrics.n_eval.tolist() == [2] * 3
    assert result.metrics.seed.tolist() == [17] * 3
    assert result.seed == baseline.seed == 17
    assert result.source_vocabulary == baseline.source_vocabulary == ("a", "b")
    np.testing.assert_array_equal(result.manual_scaler.mean_, baseline.manual_scaler.mean_)
    for name, variant in result.variants.items():
        expected = baseline.variants[name]
        assert variant.feature_names == expected.feature_names
        assert variant.diagnostic_only == expected.diagnostic_only
        assert variant.head.random_state == expected.head.random_state == 17
        for attr in ("train_features", "eval_features"):
            np.testing.assert_array_equal(getattr(variant, attr), getattr(expected, attr))
        np.testing.assert_array_equal(variant.head.X_, expected.head.X_)
        np.testing.assert_array_equal(variant.head.y_, expected.head.y_)
