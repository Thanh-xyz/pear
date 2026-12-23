"""Device validation is a constructor boundary, not backend/device discovery."""
import builtins
from unittest.mock import Mock

import numpy as np
import pytest

from src.routers.phobert import PhoBERTRouter


@pytest.fixture
def no_backend(monkeypatch):
    original_import = builtins.__import__
    imports = Mock()

    def guarded_import(name, *args, **kwargs):
        if name.split(".")[0] in {
            "torch", "transformers", "onnxruntime", "pyvi", "huggingface_hub",
        }:
            imports(name)
            raise AssertionError(f"Unexpected backend import: {name}")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    loaders = []
    for name in ("_load_local_checkpoint", "_load_pytorch_logits_fn", "_load_onnx_logits_fn"):
        spy = Mock(side_effect=AssertionError(f"Unexpected {name}"))
        monkeypatch.setattr(PhoBERTRouter, name, spy)
        loaders.append(spy)
    yield
    imports.assert_not_called()
    for spy in loaders:
        spy.assert_not_called()


class NoDeviceOperations:
    def __bool__(self):
        raise AssertionError("Device truthiness must not be evaluated")

    def __eq__(self, other):
        raise AssertionError("Device equality must not be evaluated")

    def __ne__(self, other):
        raise AssertionError("Device inequality must not be evaluated")


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8", "onnx"])
@pytest.mark.parametrize("injected_logits", [False, True])
@pytest.mark.parametrize("device", [
    None, False, True, np.bool_(False), 0, 1.5, b"cpu",
    [], ["cpu"], {}, {"device": "cpu"}, (), {"cpu"},
    np.array("cpu"), np.array(["cpu"]), np.array(["cpu", "cuda"]),
    np.array([], dtype=str), NoDeviceOperations(), "", " ", "\t\r\n", "\u2003",
])
def test_invalid_device_fails_before_comparison_or_backend(
    no_backend, backend, injected_logits, device,
):
    logits = Mock(side_effect=AssertionError("Unexpected logits call"))
    segmenter = Mock(side_effect=AssertionError("Unexpected segmentation"))
    with pytest.raises(ValueError) as error:
        PhoBERTRouter(
            device=device, backend=backend, model_dir="never-load-this-checkpoint",
            segmenter=segmenter, logits_fn=logits if injected_logits else None,
        )
    assert str(error.value) == "device must be a nonempty string (not whitespace-only)"
    logits.assert_not_called()
    segmenter.assert_not_called()


@pytest.mark.parametrize("device", ["cpu", "cuda", "cuda:0", "cuda:1", "mps", "xpu:0", "meta", "privateuseone:0", " cpu "])
def test_pytorch_keeps_nonblank_device_names_unchanged(no_backend, device):
    router = PhoBERTRouter(device=device, model_dir="never-load-this-checkpoint")
    assert router.device == device
    assert not router.is_loaded


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8", "onnx"])
def test_default_cpu_stays_lazy(no_backend, backend):
    router = PhoBERTRouter(backend=backend)
    assert router.device == "cpu"
    assert not router.is_loaded


@pytest.mark.parametrize("backend", ["pytorch_int8", "onnx"])
@pytest.mark.parametrize("device", ["cuda", "cuda:0", "mps", "xpu:0", "meta", "cpu:0", "CPU", " cpu "])
def test_cpu_only_rule_still_exact_and_preflight(no_backend, backend, device):
    logits = Mock(side_effect=AssertionError("Unexpected logits call"))
    segmenter = Mock(side_effect=AssertionError("Unexpected segmentation"))
    with pytest.raises(ValueError) as error:
        PhoBERTRouter(backend=backend, device=device, logits_fn=logits, segmenter=segmenter)
    assert str(error.value) == f"{backend} backend only supports device='cpu'"
    logits.assert_not_called()
    segmenter.assert_not_called()
