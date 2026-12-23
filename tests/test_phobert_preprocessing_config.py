"""Constructor preprocessing validation, exclusively with offline fixtures."""
import builtins
from unittest.mock import Mock, call

import numpy as np
import pytest

from src.routers.phobert import PhoBERTRouter


@pytest.fixture
def no_backend(monkeypatch):
    original_import = builtins.__import__
    blocked = {"torch", "transformers", "onnxruntime", "pyvi", "huggingface_hub"}

    def guarded_import(name, *args, **kwargs):
        if name.split(".")[0] in blocked:
            raise AssertionError(f"Unexpected backend import: {name}")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    loader = Mock(side_effect=AssertionError("Unexpected model/tokenizer load"))
    monkeypatch.setattr(PhoBERTRouter, "_load_local_checkpoint", loader)
    yield loader
    loader.assert_not_called()


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8", "onnx"])
@pytest.mark.parametrize("value", [
    "false", "true", 0, 1, None, [], [True], np.bool_(True), np.bool_(False),
])
@pytest.mark.parametrize("injected_logits", [False, True])
def test_reject_non_python_bool_before_side_effects(value, backend, injected_logits, no_backend):
    logits = Mock(side_effect=AssertionError("Unexpected logits"))
    segmenter = Mock(side_effect=AssertionError("Unexpected segmentation"))
    with pytest.raises(ValueError, match="word_segment"):
        PhoBERTRouter(
            word_segment=value, backend=backend, model_dir="never-load-this-checkpoint",
            segmenter=segmenter, logits_fn=logits if injected_logits else None,
        )
    logits.assert_not_called()
    segmenter.assert_not_called()


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8", "onnx"])
@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("value", ["tokenize", 0, 1, False, [], {}, object()])
def test_reject_noncallable_even_when_disabled(value, enabled, backend, no_backend):
    logits = Mock(side_effect=AssertionError("Unexpected logits"))
    with pytest.raises(ValueError, match="segmenter"):
        PhoBERTRouter(word_segment=enabled, segmenter=value, backend=backend, logits_fn=logits)
    logits.assert_not_called()


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8", "onnx"])
def test_none_segmenter_is_valid_and_constructor_stays_lazy(enabled, backend, no_backend):
    router = PhoBERTRouter(word_segment=enabled, segmenter=None, backend=backend)
    assert router.word_segment is enabled
    assert router.segmenter is None
    assert not router.is_loaded


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8", "onnx"])
def test_callable_runs_only_when_enabled_and_preserves_math(enabled, backend, no_backend):
    text = r"Học sinh tính $x^2  + y$ bằng bao nhiêu"
    segmenter = Mock(side_effect=lambda prose: prose.replace(" ", "_"))
    logits = Mock(side_effect=lambda batch: np.zeros((len(batch), 3)))
    router = PhoBERTRouter(word_segment=enabled, segmenter=segmenter, backend=backend,
                          logits_fn=logits, device="cpu")
    segmenter.assert_not_called()
    logits.assert_not_called()
    result = router.predict_proba([text])
    expected = r"Học_sinh_tính $x^2  + y$ bằng_bao_nhiêu" if enabled else text
    logits.assert_called_once_with([expected])
    assert segmenter.call_args_list == ([call("Học sinh tính"), call("bằng bao nhiêu")] if enabled else [])
    np.testing.assert_array_equal(result, [[0.5, 0.5, 0.5]])
