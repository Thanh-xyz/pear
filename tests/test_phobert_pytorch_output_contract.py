"""AP471: raw backend output validation, entirely fake/offline on CPU."""
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from test_phobert_tokenizer_boundary import boundary, router_for


class RawTensor:
    def __init__(self, values):
        self.values = np.asarray(values)
        self.dtype = self.values.dtype
        self.float_calls = 0

    def float(self):
        self.float_calls += 1
        raise AssertionError("Lossy float32 conversion forbidden")

    def cpu(self):
        return self

    def numpy(self):
        return self.values.copy()


def install_output(monkeypatch, output):
    model = sys.modules["transformers"].AutoModelForSequenceClassification
    monkeypatch.setattr(model, "__call__", lambda self, **feed: output())


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8"])
@pytest.mark.parametrize("values,reason", [
    (np.array([[1+2j, 0, 1]]), "finite real floating"),
    (np.array([[1+0j, 0, 1]]), "finite real floating"),
    (np.array([[True, False, True]]), "finite real floating"),
    (np.array([[1, 0, 1]]), "finite real floating"),
    (np.array([[np.nan, 0, 1]]), "finite real floating"),
    (np.array([[np.inf, 0, 1]]), "finite real floating"),
    (np.array([[-np.inf, 0, 1]]), "finite real floating"),
    (np.zeros((1, 2)), "shape"),
    (np.zeros((2, 3)), "shape"),
    (np.zeros(3), "shape"),
    (np.array([["1", "0", "1"]]), "finite real floating"),
])
def test_reject_before_dtype_conversion_and_recover(boundary, monkeypatch, backend, values, reason):
    raw = RawTensor(values)
    current = [raw]
    install_output(monkeypatch, lambda: SimpleNamespace(logits=current[0]))
    router = router_for(boundary, backend)
    with np.errstate(all="raise"), pytest.raises(ValueError, match=reason):
        router.predict_proba(["1 2"])
    assert raw.float_calls == 0
    np.testing.assert_array_equal(raw.values, values)
    current[0] = RawTensor([[0., 1., -1.]])
    np.testing.assert_allclose(router.predict_proba(["1 2"]),
                               1 / (1 + np.exp(-current[0].values)))


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8"])
@pytest.mark.parametrize("output", [SimpleNamespace(), SimpleNamespace(logits=None),
                                    SimpleNamespace(logits=[[0., 0., 0.]])])
def test_missing_or_non_tensor_logits(boundary, monkeypatch, backend, output):
    install_output(monkeypatch, lambda: output)
    with pytest.raises(ValueError, match="PyTorch.*logits"):
        router_for(boundary, backend).predict_proba(["1 2"])


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8"])
@pytest.mark.parametrize("dtype", [np.float16, np.float32, np.float64])
def test_floating_outputs_short_batches(boundary, monkeypatch, backend, dtype):
    rows = np.array([[0, 1, -1], [2, -2, .5], [-.5, 0, 3]], dtype=dtype)
    offset = 0

    def output():
        nonlocal offset
        values = rows[offset:offset + 2]
        offset += len(values)
        return SimpleNamespace(logits=RawTensor(values))

    install_output(monkeypatch, output)
    actual = router_for(boundary, backend).predict_proba(["1", "2", "3"])
    np.testing.assert_allclose(actual, 1 / (1 + np.exp(-rows.astype(float))))
    assert actual.shape == (3, 3)


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8"])
def test_finite_float64_beyond_float32_is_not_narrowed(boundary, monkeypatch, backend):
    # Temperature makes overflow-induced saturation observably incorrect.
    values = np.array([[1e100, 0., -1e100]], dtype=np.float64)
    raw = RawTensor(values)
    install_output(monkeypatch, lambda: SimpleNamespace(logits=raw))
    router = router_for(boundary, backend)
    router.temperature = 1e100
    with np.errstate(all="raise"):
        actual = router.predict_proba(["1 2"])
    np.testing.assert_allclose(actual, 1 / (1 + np.exp(-values / router.temperature)))
    assert raw.float_calls == 0
    assert np.all((actual > 0) & (actual < 1))


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8"])
@pytest.mark.parametrize("bad", [False, True])
def test_bfloat16_lossless_widening_still_checks_finite(boundary, monkeypatch, backend, bad):
    class BFloatTensor(RawTensor):
        dtype = "torch.bfloat16"

        def __init__(self):
            self.values = np.array([[np.nan if bad else 1., 0., -1.]], dtype=np.float32)
            self.float_calls = 0

        def float(self):
            self.float_calls += 1
            return RawTensor(self.values)

    raw = BFloatTensor()
    install_output(monkeypatch, lambda: SimpleNamespace(logits=raw))
    router = router_for(boundary, backend)
    if bad:
        with pytest.raises(ValueError, match="finite real floating"):
            router.predict_proba(["1 2"])
    else:
        np.testing.assert_allclose(router.predict_proba(["1 2"]),
                                   1 / (1 + np.exp(-raw.values.astype(float))))
    assert raw.float_calls == 1
