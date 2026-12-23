"""Weight safety boundary using fake backends, never real torch or transformers."""
import json
import math
import socket
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.routers.phobert_checkpoint import LABEL_ORDER, MANIFEST, load_notebook_checkpoint


class Tensor:
    def __init__(self, values, shape):
        self.values = values
        self.shape = shape


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("Network forbidden")

    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket.socket, "connect_ex", reject)
    monkeypatch.setattr(socket, "create_connection", reject)
    monkeypatch.setattr(socket, "getaddrinfo", reject)


@pytest.fixture
def backend(tmp_path, monkeypatch):
    (tmp_path / "backbone").mkdir()
    (tmp_path / "tokenizer").mkdir()
    (tmp_path / "fold.pt").touch()
    (tmp_path / MANIFEST).write_text(json.dumps({
        "architecture": "PhoBERTMultiLabelRouter", "label_order": LABEL_ORDER,
        "checkpoint": "fold.pt", "backbone_dir": "backbone", "tokenizer_dir": "tokenizer",
    }), encoding="utf-8")
    state = {
        "classifier.weight": Tensor([1.] * 6, (3, 2)),
        "classifier.bias": Tensor([0.] * 3, (3,)),
        "encoder.scale": Tensor([1., 2.], (2,)),
        "encoder.position_ids": Tensor([0, 1], (1, 2)),
    }
    payload = dict(state_dict=state, model_name="never/download", smoke_test=False, fold=1)

    class Module:
        load_state_dict = MagicMock()
        to = MagicMock()
        eval = MagicMock()

        # This fake has no registered destination parameters or buffers.
        # Real destination-state finiteness is covered by the postload suite.
        def named_parameters(self):
            return iter(())

        def named_buffers(self):
            return iter(())

    def isfinite(tensor):
        return SimpleNamespace(all=lambda: SimpleNamespace(
            item=lambda: all(math.isfinite(value) for value in tensor.values)))

    torch = SimpleNamespace(
        load=MagicMock(return_value=payload),
        is_tensor=MagicMock(side_effect=lambda value: isinstance(value, Tensor)),
        is_complex=MagicMock(return_value=False),
        isfinite=MagicMock(side_effect=isfinite),
        nn=SimpleNamespace(Module=Module, Dropout=MagicMock(), Linear=MagicMock()),
    )
    transformers = SimpleNamespace(AutoModel=MagicMock(), AutoTokenizer=MagicMock())
    transformers.AutoModel.from_pretrained.return_value.config.hidden_size = 2
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    return SimpleNamespace(root=tmp_path, state=state, payload=payload,
                           torch=torch, transformers=transformers, module=Module)


@pytest.mark.parametrize("key", ["classifier.weight", "classifier.bias", "encoder.scale"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_weights_fail_before_model_creation(backend, key, value):
    backend.state[key].values[-1] = value
    with pytest.raises(ValueError, match="non-finite") as error:
        load_notebook_checkpoint(backend.root)
    assert str(error.value) == f"state_dict entry {key!r} contains non-finite values"
    backend.transformers.AutoModel.from_pretrained.assert_not_called()
    backend.transformers.AutoTokenizer.from_pretrained.assert_not_called()
    backend.module.load_state_dict.assert_not_called()


@pytest.mark.parametrize("key", ["classifier.weight", "classifier.bias", "encoder.scale"])
@pytest.mark.parametrize("value", [None, 42, 1.5, "private-tensor-content", [1, 2], {"shape": [3]}])
def test_nontensor_entries_fail_with_key_only(backend, key, value):
    backend.state[key] = value
    with pytest.raises(ValueError) as error:
        load_notebook_checkpoint(backend.root)
    assert str(error.value) == f"state_dict entry {key!r} must be a tensor"
    backend.transformers.AutoModel.from_pretrained.assert_not_called()
    backend.module.load_state_dict.assert_not_called()


@pytest.mark.parametrize("smoke_test", [False, True])
def test_valid_float_and_integer_buffer_preserve_offline_contract(backend, smoke_test):
    backend.payload["smoke_test"] = smoke_test
    if smoke_test:
        with pytest.warns(UserWarning, match="Diagnostic smoke_test"):
            tokenizer, model, metadata = load_notebook_checkpoint(backend.root)
    else:
        tokenizer, model, metadata = load_notebook_checkpoint(backend.root)
    backend.torch.load.assert_called_once_with(
        str(backend.root / "fold.pt"), map_location="cpu", weights_only=True)
    assert backend.torch.isfinite.call_count == len(backend.state)
    backend.module.load_state_dict.assert_called_once_with(backend.state, strict=True)
    backend.module.to.assert_called_once_with("cpu")
    backend.module.eval.assert_called_once_with()
    backend.transformers.AutoModel.from_pretrained.assert_called_once_with(
        str(backend.root / "backbone"), local_files_only=True)
    backend.transformers.AutoTokenizer.from_pretrained.assert_called_once_with(
        str(backend.root / "tokenizer"), local_files_only=True)
    assert metadata["label_order"] == ["local", "flash", "pro"]
    assert metadata["smoke_test"] is smoke_test
    assert "state_dict" not in metadata


def test_weights_only_unsupported_has_no_pickle_fallback(backend):
    backend.torch.load.side_effect = TypeError("weights_only unavailable")
    with pytest.raises(TypeError, match="weights_only unavailable"):
        load_notebook_checkpoint(backend.root)
    backend.torch.load.assert_called_once_with(
        str(backend.root / "fold.pt"), map_location="cpu", weights_only=True)
    backend.transformers.AutoModel.from_pretrained.assert_not_called()


@pytest.mark.parametrize("key", [
    "classifier.weight", "classifier.bias", "encoder.scale", "encoder.position_ids",
])
@pytest.mark.parametrize("imaginary", [0., 2.])
def test_complex_tensor_fails_before_finite_check_or_backend(backend, key, imaginary):
    backend.state[key].values[0] = complex(1., imaginary)
    backend.torch.is_complex.side_effect = lambda tensor: any(
        isinstance(value, complex) for value in tensor.values)
    with pytest.raises(ValueError) as error:
        load_notebook_checkpoint(backend.root)
    assert str(error.value) == f"state_dict entry {key!r} must not be a complex tensor"
    assert all(call.args[0] is not backend.state[key]
               for call in backend.torch.isfinite.call_args_list)
    backend.transformers.AutoModel.from_pretrained.assert_not_called()
    backend.transformers.AutoTokenizer.from_pretrained.assert_not_called()
    backend.module.load_state_dict.assert_not_called()
