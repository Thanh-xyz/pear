"""AP380: synthetic CPU logits conversion, without checkpoint or tokenizer IO."""
from unittest.mock import Mock

import numpy as np
import pytest

from src.routers import phobert


@pytest.mark.parametrize("sign", [-1, 1])
@pytest.mark.parametrize("position", [(0, 0), (1, 2)])
@pytest.mark.parametrize("temperature", [0.01, 1.0, 1e100])
def test_wide_finite_cast_overflow_rejected_before_sigmoid(
    monkeypatch, sign, position, temperature,
):
    if np.finfo(np.longdouble).max <= np.finfo(np.float64).max:
        pytest.skip("longdouble has no finite range beyond float64 on this platform")
    logits = np.zeros((2, 3), dtype=np.longdouble)
    logits[position] = np.longdouble(np.finfo(np.float64).max) * 2 * sign
    original = logits.copy()
    assert np.isfinite(logits).all()
    with np.errstate(over="ignore"):
        assert not np.isfinite(logits.astype(np.float64)).all()
    sigmoid = Mock(side_effect=AssertionError("Invalid cast reached sigmoid"))
    monkeypatch.setattr(phobert, "_sigmoid", sigmoid)
    router = phobert.PhoBERTRouter(
        logits_fn=lambda batch: logits, word_segment=False, temperature=temperature,
    )
    with np.errstate(all="raise"), pytest.raises(
        ValueError, match="PhoBERT logits must be finite after float64 conversion",
    ):
        router.predict_proba(["synthetic a", "synthetic b"])
    sigmoid.assert_not_called()
    np.testing.assert_array_equal(logits, original)


@pytest.mark.parametrize("dtype", [np.float32, np.float64, np.longdouble, np.int64, np.uint64])
def test_representable_logits_keep_probabilities_and_input(dtype):
    logits = np.array([[0, 2, 4], [4, 2, 0]], dtype=dtype)
    original = logits.copy()
    router = phobert.PhoBERTRouter(
        logits_fn=lambda batch: logits, word_segment=False, temperature=2,
    )
    with np.errstate(all="raise"):
        actual = router.predict_proba(["synthetic a", "synthetic b"])
    assert actual.shape == (2, 3)
    assert np.isfinite(actual).all()
    assert ((0 <= actual) & (actual <= 1)).all()
    np.testing.assert_allclose(actual, 1 / (1 + np.exp(-original.astype(float) / 2)))
    np.testing.assert_array_equal(logits, original)


@pytest.mark.parametrize("dtype", [np.float64, np.longdouble])
@pytest.mark.parametrize("temperature", [0.01, 1.0, 1e100])
def test_representable_extremes_allow_temperature_saturation(dtype, temperature):
    limit = np.finfo(np.float64).max
    logits = np.array([[-limit, 0, limit]], dtype=dtype)
    router = phobert.PhoBERTRouter(
        logits_fn=lambda batch: logits, word_segment=False, temperature=temperature,
    )
    with np.errstate(all="raise"):
        actual = router.predict_proba(["synthetic"])
    assert actual.shape == (1, 3)
    assert np.isfinite(actual).all()
    np.testing.assert_array_equal(actual, [[0, 0.5, 1]])
