"""Injected logits hook configuration must fail closed without backend work."""
import builtins
from unittest.mock import Mock, call

import numpy as np
import pytest

import src.routers.phobert as phobert
from src.routers.phobert import PhoBERTRouter


@pytest.fixture
def no_backend(monkeypatch):
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.split(".")[0] in {
            "torch", "transformers", "onnxruntime", "pyvi", "huggingface_hub",
        }:
            raise AssertionError(f"Unexpected backend/tokenizer import: {name}")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    spies = []
    for name in ("_load_local_checkpoint", "_load_pytorch_logits_fn", "_load_onnx_logits_fn"):
        spy = Mock(side_effect=AssertionError(f"Unexpected {name}"))
        monkeypatch.setattr(PhoBERTRouter, name, spy)
        spies.append(spy)
    yield spies
    for spy in spies:
        spy.assert_not_called()


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8", "onnx"])
@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("value", [
    0, 1, -1, 1.5, complex(1, 2), False, True, "", "hook", [], [1], {},
    {"hook": 1}, object(), np.bool_(False), np.int64(2),
])
def test_invalid_hook_rejected_in_constructor_without_work(
    monkeypatch, no_backend, backend, enabled, value,
):
    segmenter = Mock(side_effect=AssertionError("Unexpected segmentation"))
    preprocess = Mock(side_effect=AssertionError("Unexpected preprocessing"))
    inference = Mock(side_effect=AssertionError("Unexpected inference"))
    monkeypatch.setattr(phobert, "segment_vietnamese_for_phobert", preprocess)
    monkeypatch.setattr(PhoBERTRouter, "predict_proba", inference)
    with pytest.raises(ValueError, match="^logits_fn must be None or callable$"):
        PhoBERTRouter(
            logits_fn=value, segmenter=segmenter, word_segment=enabled,
            backend=backend, model_dir="never-load-this-checkpoint",
        )
    segmenter.assert_not_called()
    preprocess.assert_not_called()
    inference.assert_not_called()


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8", "onnx"])
def test_none_hook_remains_unloaded_and_empty_batch_is_lazy(no_backend, backend):
    router = PhoBERTRouter(logits_fn=None, backend=backend,
                          model_dir="never-load-this-checkpoint")
    assert router._logits_fn is None
    assert not router.is_loaded
    assert router.predict_proba([]).shape == (0, 3)
    assert not router.is_loaded


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8", "onnx"])
@pytest.mark.parametrize("kind", ["function", "callable_object"])
def test_callable_not_executed_until_prediction_and_preserves_batch_order(no_backend, backend, kind):
    questions = ["third", "first", "third", "second", "first"]
    lookup = {"first": [-2., 0., 2.], "second": [1., -1., 0.], "third": [3., 2., 1.]}
    spy = Mock(side_effect=lambda batch: np.asarray([lookup[text] for text in batch]))

    def function(batch):
        return spy(batch)

    class CallableHook:
        def __bool__(self):
            raise AssertionError("Hook truthiness must not be evaluated")

        def __call__(self, batch):
            return spy(batch)

    hook = function if kind == "function" else CallableHook()
    router = PhoBERTRouter(logits_fn=hook, backend=backend, batch_size=2, word_segment=False)
    spy.assert_not_called()
    assert router.is_loaded
    assert router._logits_fn is hook
    result = router.predict_proba(questions)
    assert result.shape == (5, 3)
    expected_logits = np.asarray([lookup[text] for text in questions])
    np.testing.assert_allclose(result, 1 / (1 + np.exp(-expected_logits)), rtol=1e-15)
    assert spy.call_args_list == [call(questions[:2]), call(questions[2:4]), call(questions[4:])]
