"""Constructor float64 boundaries; synthetic logits only, no checkpoint loads."""
from fractions import Fraction
import math
from unittest.mock import Mock

import numpy as np
import pytest

from src.routers.phobert import PhoBERTRouter


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8", "onnx"])
@pytest.mark.parametrize("temperature", [
    10**1000, -(10**1000), Fraction(10**1000),
    float("nan"), float("inf"), -float("inf"),
    True, False, np.bool_(True), np.bool_(False),
    0, -1, -0.0, Fraction(1, 10**1000), Fraction(-1, 10**1000),
    "1.0", None,
], ids=[
    "huge-int", "negative-huge-int", "huge-fraction", "nan", "inf", "negative-inf",
    "true", "false", "numpy-true", "numpy-false", "zero", "negative", "negative-zero",
    "positive-underflow", "negative-underflow", "string", "none",
])
def test_invalid_temperature_fails_before_any_backend_or_callback(monkeypatch, backend, temperature):
    load = Mock(side_effect=AssertionError("backend must not load"))
    monkeypatch.setattr(PhoBERTRouter, "_load_local_checkpoint", load)
    monkeypatch.setattr(PhoBERTRouter, "_load_pytorch_logits_fn", load)
    monkeypatch.setattr(PhoBERTRouter, "_load_onnx_logits_fn", load)
    logits = Mock(side_effect=AssertionError("logits must not run"))
    segmenter = Mock(side_effect=AssertionError("segmenter must not run"))
    # Exercise both lazy checkpoint configuration and injected inference.
    for callback in (None, logits):
        with pytest.raises(ValueError, match="temperature must be a finite positive number"):
            PhoBERTRouter(model_dir="/nonexistent/AP429", backend=backend,
                          temperature=temperature, segmenter=segmenter, logits_fn=callback)
    assert load.call_count == logits.call_count == segmenter.call_count == 0


def test_smallest_positive_float64_accepts_saturation_without_numeric_errors():
    temperature = float.fromhex("0x0.0000000000001p-1022")
    assert temperature == math.ulp(0.0)
    logits = Mock(return_value=np.array([[-1.0, 0.0, 1.0]]))
    router = PhoBERTRouter(temperature=temperature, word_segment=False, logits_fn=logits)
    with np.errstate(all="raise"):
        probabilities = router.predict_proba(["synthetic"])
    assert router.temperature == temperature
    assert np.isfinite(probabilities).all()
    assert ((probabilities >= 0) & (probabilities <= 1)).all()
    np.testing.assert_array_equal(probabilities, [[0.0, 0.5, 1.0]])
    assert logits.call_count == 1


@pytest.mark.parametrize("temperature", [1, 0.5, 2.0, np.float32(0.5),
                                         np.float64(2), Fraction(1, 2),
                                         float.fromhex("0x1.fffffffffffffp+1023")])
def test_valid_temperature_preserves_independent_sigmoid(temperature):
    logits = np.array([[-2.0, 0.0, 2.0]])
    callback = Mock(return_value=logits)
    router = PhoBERTRouter(temperature=temperature, word_segment=False, logits_fn=callback)
    actual = router.predict_proba(["synthetic"])
    expected = [[1 / (1 + math.exp(-float(z) / float(temperature))) for z in logits[0]]]
    assert type(router.temperature) is float
    np.testing.assert_allclose(actual, expected, rtol=1e-15, atol=0)
    assert callback.call_count == 1
