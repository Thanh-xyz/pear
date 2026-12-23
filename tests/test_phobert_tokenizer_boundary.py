"""Exercise real loader closures with synthetic tensors; no ML runtime or downloads."""
import builtins
from contextlib import contextmanager
import socket
import sys
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

from src.routers.phobert import PhoBERTRouter


@pytest.fixture
def boundary(monkeypatch, tmp_path):
    state = SimpleNamespace(
        pretrained=[], token_calls=[], feeds=[], moves=[], model_events=[],
        input_names=["input_ids", "attention_mask"], missing=None,
        outputs_empty=False, inference=False, input_types={},
    )

    class Tensor:
        def __init__(self, values):
            self.values = np.asarray(values)

        def to(self, device):
            assert device == "cpu"
            state.moves.append(self)
            return self

        def float(self):
            return self

        def cpu(self):
            return self

        def numpy(self):
            return self.values.copy()

    class Tokenizer:
        @classmethod
        def from_pretrained(cls, directory, **kwargs):
            assert directory == str(tmp_path)
            assert kwargs == {"local_files_only": True}
            state.pretrained.append(("tokenizer", directory, kwargs))
            return cls()

        def __call__(self, batch, **kwargs):
            assert kwargs == dict(padding=True, truncation=True,
                                  max_length=state.max_length,
                                  return_tensors=state.return_tensors)
            state.token_calls.append((list(batch), kwargs.copy()))
            rows = [[int(x) for x in text.split()][:kwargs["max_length"]]
                    for text in batch]
            width = max(map(len, rows))
            ids = np.zeros((len(rows), width), dtype=np.int32)
            mask = np.zeros_like(ids)
            for i, row in enumerate(rows):
                ids[i, :len(row)] = row
                mask[i, :len(row)] = 1
            encoded = {"input_ids": ids, "attention_mask": mask,
                       "token_type_ids": np.zeros_like(ids)}
            if state.missing:
                encoded.pop(state.missing, None)
            if kwargs["return_tensors"] == "pt":
                encoded = {name: Tensor(value) for name, value in encoded.items()}
            return encoded

    def logits(feed):
        ids = feed["input_ids"]
        # Depend on row contents, padding and truncation, not batch position.
        return np.column_stack((ids[:, 0] / 10,
                                np.count_nonzero(ids, axis=1) / 10,
                                ids.sum(axis=1) / 100))

    class Model:
        @classmethod
        def from_pretrained(cls, directory, **kwargs):
            assert directory == str(tmp_path)
            assert kwargs == {"local_files_only": True}
            state.pretrained.append(("model", directory, kwargs))
            return cls()

        def to(self, device):
            assert device == "cpu"
            state.model_events.append("to")
            return self

        def eval(self):
            state.model_events.append("eval")
            return self

        def __call__(self, **feed):
            assert state.inference
            assert state.model_events == ["to", "eval"]
            assert all(any(tensor is moved for moved in state.moves)
                       for tensor in feed.values())
            arrays = {name: tensor.values.copy() for name, tensor in feed.items()}
            state.feeds.append(arrays)
            return SimpleNamespace(logits=Tensor(logits(arrays)))

    class Session:
        def __init__(self, path, *, providers):
            assert path == str(tmp_path / "model.onnx")
            assert providers == ["CPUExecutionProvider"]

        def get_inputs(self):
            return [SimpleNamespace(name=name, type=state.input_types.get(name, "tensor(int64)"))
                    for name in state.input_names]

        def run(self, outputs, feed):
            assert outputs is None
            assert set(feed) == set(state.input_names)
            for name, value in feed.items():
                declared = state.input_types.get(name, "tensor(int64)")
                assert value.dtype == {"tensor(int32)": np.dtype(np.int32),
                                       "tensor(int64)": np.dtype(np.int64)}[declared]
            state.feeds.append({name: value.copy() for name, value in feed.items()})
            return [] if state.outputs_empty else [logits(feed)]

    @contextmanager
    def inference_mode():
        assert not state.inference
        state.inference = True
        try:
            yield
        finally:
            state.inference = False

    torch = ModuleType("torch")
    torch.inference_mode = inference_mode
    torch.nn = SimpleNamespace(Linear=object())
    torch.qint8 = object()

    def quantize_dynamic(model, layers, *, dtype):
        assert layers == {torch.nn.Linear}
        assert dtype is torch.qint8
        return model

    torch.ao = SimpleNamespace(quantization=SimpleNamespace(quantize_dynamic=quantize_dynamic))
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
            raise AssertionError(f"Real framework/download import forbidden: {name}")
        return original_import(name, *args, **kwargs)

    def no_network(*args, **kwargs):
        raise AssertionError("Network/download forbidden in tokenizer boundary tests")

    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(builtins, "__import__", guarded_import)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket.socket, "connect_ex", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    (tmp_path / "model.onnx").write_bytes(b"synthetic graph: never parsed")
    state.directory = tmp_path
    return state


def router_for(state, backend, max_length=8, batch_size=2):
    state.max_length = max_length
    state.return_tensors = "np" if backend == "onnx" else "pt"
    return PhoBERTRouter(model_dir=state.directory, backend=backend,
                         max_length=max_length, batch_size=batch_size,
                         word_segment=False, device="cpu")


@pytest.mark.parametrize("backend,input_names", [
    ("pytorch", None),
    ("pytorch_int8", None),
    ("onnx", ["input_ids"]),
    ("onnx", ["attention_mask", "input_ids"]),
    ("onnx", ["token_type_ids", "input_ids", "attention_mask"]),
])
@pytest.mark.parametrize("max_length,batch_size", [(8, 2), (11, 3)])
def test_real_loaders_tokenizer_feed_and_short_final_batch(
    boundary, backend, input_names, max_length, batch_size,
):
    state = boundary
    if input_names is not None:
        state.input_names = input_names
    router = router_for(state, backend, max_length, batch_size)
    # Five distinct, mixed-length rows, including two longer than the limit.
    rows = [list(range(start, start + length))
            for start, length in [(1, 2), (11, 14), (31, 1), (41, 6), (51, 12)]]
    questions = [" ".join(map(str, row)) for row in rows]
    actual = router.predict_proba(questions)
    expected_logits = np.array([
        [row[0] / 10, min(len(row), max_length) / 10,
         sum(row[:max_length]) / 100] for row in rows
    ])
    np.testing.assert_allclose(actual, 1 / (1 + np.exp(-expected_logits)), rtol=1e-14)
    assert actual.shape == (5, 3)
    assert [batch for batch, _ in state.token_calls] == [
        questions[i:i + batch_size] for i in range(0, 5, batch_size)
    ]
    assert [len(feed["input_ids"]) for feed in state.feeds] == (
        [2, 2, 1] if batch_size == 2 else [3, 2]
    )
    for start, feed in zip(range(0, 5, batch_size), state.feeds):
        batch_rows = [row[:max_length] for row in rows[start:start + batch_size]]
        width = max(map(len, batch_rows))
        ids = np.array([row + [0] * (width - len(row)) for row in batch_rows])
        np.testing.assert_array_equal(feed["input_ids"], ids)
        if "attention_mask" in feed:
            np.testing.assert_array_equal(feed["attention_mask"], ids != 0)
        if "token_type_ids" in feed:
            np.testing.assert_array_equal(feed["token_type_ids"], np.zeros_like(ids))
        assert set(feed) == (set(input_names) if backend == "onnx" else
                             {"input_ids", "attention_mask", "token_type_ids"})
    assert [kind for kind, _, _ in state.pretrained] == (
        ["tokenizer"] if backend == "onnx" else ["tokenizer", "model"]
    )


@pytest.mark.parametrize("missing", ["input_ids", "attention_mask", "token_type_ids"])
def test_onnx_rejects_missing_required_tokenizer_input_before_run(boundary, missing):
    boundary.input_names = ["input_ids", "attention_mask", "token_type_ids"]
    boundary.missing = missing
    router = router_for(boundary, "onnx")
    with pytest.raises(RuntimeError, match=f"Tokenizer output missing ONNX inputs:.*{missing}"):
        router.predict_proba(["1 2 3"])
    assert not boundary.feeds


def test_onnx_rejects_empty_output_list(boundary):
    boundary.outputs_empty = True
    router = router_for(boundary, "onnx")
    with pytest.raises(RuntimeError, match="ONNX InferenceSession returned no outputs"):
        router.predict_proba(["1 2 3"])
    assert len(boundary.feeds) == 1
