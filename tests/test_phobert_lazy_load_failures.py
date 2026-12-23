"""Initialization faults and same-router retries, using only in-process fake backends."""
import builtins
from contextlib import nullcontext
import socket
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from src.routers.phobert import PhoBERTRouter
from src.routers import phobert_checkpoint


class InjectedLoadError(RuntimeError):
    pass


class Tensor:
    def __init__(self, values):
        self.values = np.asarray(values)

    def to(self, device):
        assert device == "cpu"
        return self

    def float(self):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self.values.copy()


@pytest.fixture
def fake_backends(monkeypatch):
    state = SimpleNamespace(
        fault=None, armed=True, tokenizers=[], models=[], sessions=[],
        pretrained=[], used=[], quantized=[], quant_calls=[], session_calls=[],
    )

    def trip(stage):
        if state.armed and state.fault == stage:
            raise InjectedLoadError(stage)

    class Tokenizer:
        poisoned = False

        @classmethod
        def from_pretrained(cls, directory, **kwargs):
            assert kwargs == {"local_files_only": True}
            state.pretrained.append(("tokenizer", directory, kwargs))
            trip("tokenizer")
            obj = cls()
            state.tokenizers.append(obj)
            return obj

        def __call__(self, batch, **kwargs):
            assert not self.poisoned
            state.used.append(self)
            values = np.ones((len(batch), 2), dtype=np.int64)
            return {"input_ids": Tensor(values) if kwargs["return_tensors"] == "pt" else values}

    class Model:
        poisoned = False
        moved = False
        evaluated = False

        @classmethod
        def from_pretrained(cls, directory, **kwargs):
            assert kwargs == {"local_files_only": True}
            state.pretrained.append(("model", directory, kwargs))
            trip("model")
            obj = cls()
            state.models.append(obj)
            return obj

        def to(self, device):
            assert device == "cpu"
            trip("to")
            self.moved = True
            return self

        def eval(self):
            trip("eval")
            self.evaluated = True
            return self

        def __call__(self, **inputs):
            assert not self.poisoned and self.moved and self.evaluated
            state.used.append(self)
            n = len(inputs["input_ids"].values)
            return SimpleNamespace(logits=Tensor(np.tile([0.0, np.log(3), -np.log(3)], (n, 1))))

    class Session:
        poisoned = False

        def __init__(self, path, *, providers):
            assert providers == ["CPUExecutionProvider"]
            state.session_calls.append(path)
            trip("session")
            state.sessions.append(self)

        def get_inputs(self):
            trip("get_inputs")
            if state.armed and state.fault == "no_inputs":
                return []
            # Match the tokenizer's int64 rank-two output so retry tests reach
            # inference rather than failing the ONNX metadata preflight.
            return [SimpleNamespace(name="input_ids", type="tensor(int64)", shape=[None, 2])]

        def run(self, outputs, feed):
            assert not self.poisoned
            assert outputs is None and set(feed) == {"input_ids"}
            assert feed["input_ids"].dtype == np.int64
            state.used.append(self)
            return [np.tile([0.0, np.log(3), -np.log(3)], (len(feed["input_ids"]), 1))]

    linear = type("Linear", (), {})
    qint8 = object()

    def quantize(model, layers, *, dtype):
        assert model.moved and model.evaluated
        assert layers == {linear} and dtype is qint8
        state.quant_calls.append(model)
        trip("quantize")
        result = Model()
        result.moved = result.evaluated = True
        state.quantized.append(result)
        return result

    torch = ModuleType("torch")
    torch.inference_mode = nullcontext
    torch.nn = SimpleNamespace(Linear=linear)
    torch.qint8 = qint8
    torch.ao = SimpleNamespace(quantization=SimpleNamespace(quantize_dynamic=quantize))
    torch.quantization = SimpleNamespace(quantize_dynamic=quantize)
    transformers = ModuleType("transformers")
    transformers.AutoTokenizer = Tokenizer
    transformers.AutoModelForSequenceClassification = Model
    ort = ModuleType("onnxruntime")
    ort.InferenceSession = Session
    modules = {"torch": torch, "transformers": transformers, "onnxruntime": ort}
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name in modules:
            return modules[name]
        if name.split(".")[0] in {
            "torch", "transformers", "onnxruntime", "huggingface_hub", "pyvi",
        }:
            raise AssertionError(f"Real backend/client import forbidden: {name}")
        return original_import(name, *args, **kwargs)

    def forbidden_network(*args, **kwargs):
        raise AssertionError("Network forbidden in lazy-load regression")

    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(builtins, "__import__", guarded_import)
    monkeypatch.setattr(socket.socket, "connect", forbidden_network)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden_network)
    monkeypatch.setattr(socket, "create_connection", forbidden_network)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden_network)
    real_checkpoint_loader = Mock(side_effect=AssertionError("Real checkpoint loader forbidden"))
    monkeypatch.setattr(phobert_checkpoint, "load_notebook_checkpoint", real_checkpoint_loader)
    state.torch = torch
    yield state
    real_checkpoint_loader.assert_not_called()


CASES = [
    (backend, fault, "ao")
    for backend in ["pytorch", "pytorch_int8"]
    for fault in ["tokenizer", "model", "to", "eval"]
] + [
    ("pytorch_int8", "quantize", api) for api in ["ao", "legacy"]
] + [
    ("onnx", fault, "ao") for fault in ["tokenizer", "session", "get_inputs", "no_inputs"]
]


@pytest.mark.parametrize("backend,fault,quant_api", CASES)
def test_failed_initialization_is_unpublished_and_retry_uses_fresh_backend(
    tmp_path, fake_backends, backend, fault, quant_api,
):
    state = fake_backends
    state.fault = fault
    if quant_api == "legacy":
        state.torch.ao = None
    if backend == "onnx":
        (tmp_path / "model.onnx").write_bytes(b"fake graph; never parsed")
    router = PhoBERTRouter(model_dir=tmp_path, backend=backend, word_segment=False)
    assert not router.is_loaded and router._logits_fn is None
    # No inputs must not initialize anything, even with a pending load fault.
    assert router.predict_proba([]).shape == (0, 3)
    assert not state.pretrained and not state.session_calls
    error_type = RuntimeError if fault == "no_inputs" else InjectedLoadError
    message = "reports no inputs" if fault == "no_inputs" else fault
    with pytest.raises(error_type, match=message):
        router.predict_proba(["Câu hỏi offline"])
    assert not router.is_loaded
    assert router._logits_fn is None
    assert not state.used  # no incomplete backend reached inference

    abandoned = state.tokenizers + state.models + state.sessions + state.quantized
    counts = tuple(map(len, (state.tokenizers, state.models, state.sessions)))
    for resource in abandoned:
        resource.poisoned = True
    state.armed = False
    scores = router.predict_proba(["Câu hỏi offline"])
    np.testing.assert_allclose(scores, [[0.5, 0.75, 0.25]], rtol=1e-14)
    assert router.is_loaded and callable(router._logits_fn)
    assert len(state.tokenizers) == counts[0] + 1
    if backend == "onnx":
        assert len(state.sessions) == counts[2] + 1
        assert state.used == [state.tokenizers[-1], state.sessions[-1]]
    else:
        assert len(state.models) == counts[1] + 1
        expected_model = state.quantized[-1] if backend == "pytorch_int8" else state.models[-1]
        assert state.used == [state.tokenizers[-1], expected_model]
        if backend == "pytorch_int8":
            assert state.quant_calls[-1] is state.models[-1]
            assert len(state.quant_calls) == (2 if fault == "quantize" else 1)
    assert all(all(used is not stale for stale in abandoned) for used in state.used)
    assert all(path == str(tmp_path) and kw == {"local_files_only": True}
               for _, path, kw in state.pretrained)
    # Once fully initialized, the same callable is retained without reloading.
    published = router._logits_fn
    loads = (len(state.pretrained), len(state.session_calls), len(state.quant_calls))
    np.testing.assert_allclose(router.predict_proba(["Câu hỏi offline"]), scores)
    assert router._logits_fn is published
    assert loads == (len(state.pretrained), len(state.session_calls), len(state.quant_calls))
