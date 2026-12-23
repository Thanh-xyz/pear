"""AP371: synthetic float64 ingestion boundary; no encoder or held-out IO."""
import numpy as np
import pandas as pd
import pytest
from sklearn.base import BaseEstimator, ClassifierMixin

from eval import feature_ablation as ablation


class RecordingHead(ClassifierMixin, BaseEstimator):
    def fit(self, X, y):
        assert X.dtype == np.float64
        assert np.isfinite(X).all()
        self.X_ = X.copy()
        return self


def make_fixture():
    train = pd.DataFrame({
        "id": ["002", "001"], "group_id": ["b", "a"],
        "question": ["x + 2 = 4", "x^2 = 9"],
        "source": ["z", "a"], "gold": ["2", "1"],
    }, index=[8, 3])
    evaluation = pd.DataFrame({
        "id": ["004", "003"], "group_id": ["d", "c"],
        "question": ["x + 7 = 8", "x^3 = 27"],
        "source": ["unseen", "a"],
    }, index=[3, 8])
    mapping = {key: np.array([i, -i, 0.25], dtype=np.float64)
               for i, key in enumerate(["003", "004", "001", "002"], start=1)}
    return train, evaluation, mapping


@pytest.mark.parametrize("bad_id", ["001", "003"])
@pytest.mark.parametrize("sign", [-1, 1])
def test_finite_longdouble_overflow_rejected_before_any_fit_or_evaluator(monkeypatch, bad_id, sign):
    if np.finfo(np.longdouble).max <= np.finfo(np.float64).max:
        pytest.skip("longdouble has no finite range beyond float64 on this platform")
    train, evaluation, mapping = make_fixture()
    value = np.longdouble(np.finfo(np.float64).max) * np.longdouble(2) * sign
    mapping[bad_id] = np.array([1, value, 0], dtype=np.longdouble)
    before = mapping[bad_id].copy()
    assert np.isfinite(before).all()
    calls = []

    def forbidden(*args, **kwargs):
        calls.append("fit_or_evaluator")
        pytest.fail("Invalid embedding reached fit/evaluator")

    monkeypatch.setattr(ablation.StandardScaler, "fit", forbidden)
    monkeypatch.setattr(RecordingHead, "fit", forbidden)
    # The API must raise its own ID-specific error even under strict NumPy policy.
    with np.errstate(over="raise"), pytest.raises(
        ValueError, match=rf"Embedding for ID {bad_id}.*finite after float64 conversion"
    ):
        ablation.run_embedding_feature_ablation(
            train, evaluation, mapping, target_col="gold",
            evaluator=forbidden, head=RecordingHead(),
        )
    assert calls == []
    np.testing.assert_array_equal(mapping[bad_id], before)
    assert mapping[bad_id].dtype == before.dtype


@pytest.mark.parametrize("kind", ["float32", "float64", "int64", "uint64",
                                      "longdouble", "subnormal", "zero"])
def test_valid_vectors_remain_finite_ordered_and_unmodified(kind):
    train, evaluation, mapping = make_fixture()
    for i, key in enumerate(mapping, start=1):
        if kind == "subnormal":
            tiny = np.nextafter(np.float64(0), np.float64(1))
            mapping[key] = np.array([i * tiny, -i * tiny, 0.0])
        elif kind == "zero":
            mapping[key] = np.array([0.0, -0.0, 0.0])
        else:
            mapping[key] = np.array([i, i + 4, i + 8], dtype=kind)
    originals = {key: vector.copy() for key, vector in mapping.items()}
    original_frames = [frame.copy(deep=True) for frame in (train, evaluation)]
    seen = []

    def evaluate(head, X, frame):
        assert X.dtype == np.float64 and np.isfinite(X).all()
        np.testing.assert_array_equal(X[:, :3], [originals[key] for key in frame.id])
        seen.append(X.copy())
        return {}

    result = ablation.run_embedding_feature_ablation(
        train, evaluation, mapping, target_col="gold",
        evaluator=evaluate, head=RecordingHead(),
    )
    assert len(seen) == len(result.variants) == 3
    assert result.variants["embedding_only"].train_features.shape == (2, 3)
    assert result.variants["embedding_only"].eval_features.shape == (2, 3)
    for variant in result.variants.values():
        np.testing.assert_array_equal(variant.head.X_, variant.train_features)
        for frame, matrix in ((train, variant.train_features), (evaluation, variant.eval_features)):
            expected = np.stack([originals[key] for key in frame.id]).astype(np.float64)
            assert matrix.dtype == np.float64 and np.isfinite(matrix).all()
            np.testing.assert_array_equal(matrix[:, :3], expected)
            np.testing.assert_array_equal(np.signbit(matrix[:, :3]), np.signbit(expected))
    assert list(mapping) == list(originals)
    for key, vector in mapping.items():
        assert vector.dtype == originals[key].dtype
        np.testing.assert_array_equal(vector, originals[key])
        np.testing.assert_array_equal(np.signbit(vector), np.signbit(originals[key]))
    for frame, original in zip((train, evaluation), original_frames):
        pd.testing.assert_frame_equal(frame, original)
