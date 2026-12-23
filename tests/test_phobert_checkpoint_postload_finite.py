"""Finite source != finite loaded state: offline destination-dtype regressions."""
import json
import socket
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.routers.phobert_checkpoint import load_notebook_checkpoint


@pytest.fixture
def checkpoint(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch", reason="Post-load dtype checks require real torch")

    def reject(*args, **kwargs):
        raise AssertionError("Network/forward forbidden during checkpoint loading")

    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket, "create_connection", reject)

    class Encoder(torch.nn.Module):
        config = SimpleNamespace(hidden_size=2)

        def __init__(self):
            super().__init__()
            self.scale = torch.nn.Parameter(torch.ones(2, dtype=torch.float32))
            self.register_buffer("offset", torch.zeros(2, dtype=torch.float32))
            self.register_buffer("positions", torch.arange(2), persistent=True)
            self.register_buffer("scratch", torch.zeros(2), persistent=False)

        forward = reject

    encoder = Encoder()
    transformers = MagicMock()
    transformers.AutoModel.from_pretrained.return_value = encoder
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    for directory in ("backbone", "tokenizer"):
        (tmp_path / directory).mkdir()
    (tmp_path / "phobert_checkpoint.json").write_text(json.dumps({
        "architecture": "PhoBERTMultiLabelRouter",
        "label_order": ["local", "flash", "pro"],
        "checkpoint": "fold.pt", "backbone_dir": "backbone",
        "tokenizer_dir": "tokenizer",
    }))
    state = {f"encoder.{key}": value.clone() for key, value in encoder.state_dict().items()}
    state.update({"classifier.weight": torch.ones(3, 2, dtype=torch.float64),
                  "classifier.bias": torch.zeros(3, dtype=torch.float64)})
    return torch, tmp_path, state, encoder, transformers


@pytest.mark.parametrize("key", ["classifier.weight", "classifier.bias", "encoder.scale", "encoder.offset"])
@pytest.mark.parametrize("sign", [-1, 1])
def test_finite_source_overflows_loaded_parameter_or_buffer(checkpoint, monkeypatch, key, sign):
    torch, root, state, _, transformers = checkpoint
    state[key] = torch.full(state[key].shape, sign * 1e100, dtype=torch.float64)
    # AP351 handles non-finite sources; every source here is explicitly finite.
    assert all(torch.isfinite(value).all().item() for value in state.values())
    torch.save(dict(state_dict=state, model_name="offline/fake", fold=1, smoke_test=False), root / "fold.pt")
    converted = []
    original_to = torch.nn.Module.to

    def tracked_to(model, *args, **kwargs):
        result = original_to(model, *args, **kwargs)
        converted.append((args, result.state_dict()[key].clone()))
        return result

    monkeypatch.setattr(torch.nn.Module, "to", tracked_to)
    with pytest.raises(ValueError, match=rf"Loaded model state '{key}'.*non-finite.*CPU conversion") as error:
        load_notebook_checkpoint(root)
    assert "tensor(" not in str(error.value)
    assert len(converted) == 1 and converted[0][0] == ("cpu",)
    destination = converted[0][1]
    assert destination.device.type == "cpu" and destination.dtype == torch.float32
    assert torch.isinf(destination).all().item()
    transformers.AutoTokenizer.from_pretrained.assert_not_called()


@pytest.mark.parametrize("smoke_test", [False, True])
def test_valid_finite_float64_checkpoint_remains_cpu_eval(checkpoint, smoke_test):
    torch, root, state, _, transformers = checkpoint
    torch.save(dict(state_dict=state, model_name="offline/fake", fold=1, smoke_test=smoke_test), root / "fold.pt")
    if smoke_test:
        with pytest.warns(UserWarning, match="Diagnostic smoke_test"):
            tokenizer, model, metadata = load_notebook_checkpoint(root)
    else:
        tokenizer, model, metadata = load_notebook_checkpoint(root)
    assert tokenizer is transformers.AutoTokenizer.from_pretrained.return_value
    assert metadata["smoke_test"] is smoke_test
    assert all(not module.training for module in model.modules())
    for value in list(model.parameters()) + list(model.buffers()):
        assert value.device.type == "cpu" and torch.isfinite(value).all().item()
    for key, value in state.items():
        loaded = model.state_dict()[key]
        torch.testing.assert_close(loaded, value.to(loaded.dtype))
    assert model.classifier.weight.dtype == torch.float32


def test_nonpersistent_destination_buffer_is_also_checked(checkpoint):
    torch, root, state, encoder, transformers = checkpoint
    assert "encoder.scratch" not in state
    encoder.scratch.fill_(float("nan"))
    torch.save(dict(state_dict=state, model_name="offline/fake", fold=1, smoke_test=False), root / "fold.pt")
    with pytest.raises(ValueError, match="Loaded model state 'encoder.scratch'.*non-finite"):
        load_notebook_checkpoint(root)
    transformers.AutoTokenizer.from_pretrained.assert_not_called()
