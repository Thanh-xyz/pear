"""Reject complex checkpoint dtypes before constructing or copying real state."""
import json
import socket
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.routers.phobert_checkpoint import LABEL_ORDER, MANIFEST, load_notebook_checkpoint


@pytest.fixture
def checkpoint(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch", reason="Complex dtype regression requires real torch")

    def reject(*args, **kwargs):
        raise AssertionError("Network forbidden")

    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket.socket, "connect_ex", reject)
    monkeypatch.setattr(socket, "create_connection", reject)
    monkeypatch.setattr(socket, "getaddrinfo", reject)

    class Encoder(torch.nn.Module):
        config = SimpleNamespace(hidden_size=2)

        def __init__(self):
            super().__init__()
            self.scale = torch.nn.Parameter(torch.ones(2))
            self.register_buffer("positions", torch.arange(2))

    encoder = Encoder()
    transformers = MagicMock()
    transformers.AutoModel.from_pretrained.return_value = encoder
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    for directory in ("backbone", "tokenizer"):
        (tmp_path / directory).mkdir()
    (tmp_path / MANIFEST).write_text(json.dumps({
        "architecture": "PhoBERTMultiLabelRouter", "label_order": LABEL_ORDER,
        "checkpoint": "fold.pt", "backbone_dir": "backbone", "tokenizer_dir": "tokenizer",
    }), encoding="utf-8")
    state = {f"encoder.{key}": value.clone() for key, value in encoder.state_dict().items()}
    state.update({"classifier.weight": torch.ones(3, 2), "classifier.bias": torch.zeros(3)})
    return SimpleNamespace(torch=torch, root=tmp_path, state=state, transformers=transformers)


@pytest.mark.parametrize("dtype", ["complex64", "complex128"])
@pytest.mark.parametrize("imaginary", [0., 2.])
@pytest.mark.parametrize("key", [
    "classifier.weight", "classifier.bias", "encoder.scale", "encoder.positions",
])
def test_complex_state_rejected_before_backend_or_copy(checkpoint, monkeypatch, dtype, imaginary, key):
    torch = checkpoint.torch
    state = checkpoint.state
    state[key] = torch.full(state[key].shape, complex(1., imaginary), dtype=getattr(torch, dtype))
    assert torch.isfinite(state[key]).all().item()
    torch.save(dict(state_dict=state, model_name="offline/fake", fold=1, smoke_test=False),
               checkpoint.root / "fold.pt")
    copy = MagicMock(side_effect=AssertionError("State copy forbidden"))
    monkeypatch.setattr(torch.nn.Module, "load_state_dict", copy)
    with pytest.raises(ValueError) as error:
        load_notebook_checkpoint(checkpoint.root)
    assert str(error.value) == f"state_dict entry {key!r} must not be a complex tensor"
    checkpoint.transformers.AutoModel.from_pretrained.assert_not_called()
    checkpoint.transformers.AutoTokenizer.from_pretrained.assert_not_called()
    copy.assert_not_called()


def test_real_parameters_and_integer_buffer_still_load(checkpoint):
    torch = checkpoint.torch
    torch.save(dict(state_dict=checkpoint.state, model_name="offline/fake", fold=1, smoke_test=False),
               checkpoint.root / "fold.pt")
    _, model, _ = load_notebook_checkpoint(checkpoint.root)
    assert model.encoder.positions.dtype == torch.int64
    assert not model.training
    for key, value in checkpoint.state.items():
        torch.testing.assert_close(model.state_dict()[key], value)
