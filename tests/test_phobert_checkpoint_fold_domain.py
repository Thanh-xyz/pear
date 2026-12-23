"""Fold provenance validation with fake, offline-only checkpoint backends."""
from contextlib import nullcontext
import json
import socket
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock
import warnings

import pytest

from src.routers.phobert_checkpoint import LABEL_ORDER, MANIFEST, load_notebook_checkpoint


@pytest.fixture
def backend(tmp_path, monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("Network forbidden")

    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, reject)
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, reject)
    for name in ("backbone", "tokenizer"):
        (tmp_path / name).mkdir()
    (tmp_path / "fold.pt").touch()
    (tmp_path / MANIFEST).write_text(json.dumps({
        "architecture": "PhoBERTMultiLabelRouter", "label_order": LABEL_ORDER,
        "checkpoint": "fold.pt", "backbone_dir": "backbone", "tokenizer_dir": "tokenizer",
    }), encoding="utf-8")
    state = {"classifier.weight": SimpleNamespace(shape=(3, 2)),
             "classifier.bias": SimpleNamespace(shape=(3,))}
    payload = dict(state_dict=state, model_name="offline/provenance", fold=0, smoke_test=False)

    class Module:
        load_state_dict = MagicMock()
        to = MagicMock()
        eval = MagicMock()

        def named_parameters(self):
            return iter(())

        def named_buffers(self):
            return iter(())

    torch = SimpleNamespace(
        load=MagicMock(return_value=payload), is_tensor=MagicMock(return_value=True),
        isfinite=MagicMock(return_value=SimpleNamespace(
            all=lambda: SimpleNamespace(item=lambda: True))),
        nn=SimpleNamespace(Module=Module, Dropout=MagicMock(), Linear=MagicMock()),
    )
    transformers = SimpleNamespace(AutoModel=MagicMock(), AutoTokenizer=MagicMock())
    transformers.AutoModel.from_pretrained.return_value.config.hidden_size = 2
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    return SimpleNamespace(root=tmp_path, payload=payload, torch=torch,
                           transformers=transformers, module=Module)


@pytest.mark.parametrize("fold", [-1, -2, -1000000, -(10**100), True, False,
                                  -1.0, 0.0, 1.0, "-1", "0", "1", None])
@pytest.mark.parametrize("smoke_test", [False, True])
def test_invalid_fold_rejected_before_backend_or_metadata(backend, fold, smoke_test):
    backend.payload.update(fold=fold, smoke_test=smoke_test)
    returned = []
    with warnings.catch_warnings(record=True) as emitted:
        warnings.simplefilter("always")
        with pytest.raises(ValueError, match="fold"):
            returned.append(load_notebook_checkpoint(backend.root))
    assert returned == []  # No apparently valid metadata/result escapes.
    assert emitted == []  # Invalid smoke provenance must not get a diagnostic success warning.
    backend.transformers.AutoModel.from_pretrained.assert_not_called()
    backend.transformers.AutoTokenizer.from_pretrained.assert_not_called()
    backend.module.load_state_dict.assert_not_called()
    backend.torch.is_tensor.assert_not_called()
    assert backend.payload["fold"] is fold  # No coercion/clamping of invalid provenance.


@pytest.mark.parametrize("fold", [0, 1, 2, 1000000, 10**100])
@pytest.mark.parametrize("smoke_test", [False, True])
def test_nonnegative_python_int_preserves_provenance(backend, fold, smoke_test):
    backend.payload.update(fold=fold, smoke_test=smoke_test)
    context = pytest.warns(UserWarning, match="Diagnostic smoke_test") if smoke_test else nullcontext()
    with context:
        tokenizer, model, metadata = load_notebook_checkpoint(backend.root)
    assert metadata == {"fold": fold, "smoke_test": smoke_test,
                        "model_name": "offline/provenance", "label_order": LABEL_ORDER}
    assert type(metadata["fold"]) is int
    assert backend.payload["fold"] == fold
    assert "label_order" not in backend.payload
    assert tokenizer is backend.transformers.AutoTokenizer.from_pretrained.return_value
    assert isinstance(model, backend.module)
    backend.torch.load.assert_called_once_with(
        str(backend.root / "fold.pt"), map_location="cpu", weights_only=True)
    backend.transformers.AutoModel.from_pretrained.assert_called_once_with(
        str(backend.root / "backbone"), local_files_only=True)
    backend.transformers.AutoTokenizer.from_pretrained.assert_called_once_with(
        str(backend.root / "tokenizer"), local_files_only=True)
    backend.module.load_state_dict.assert_called_once_with(backend.payload["state_dict"], strict=True)
    backend.module.to.assert_called_once_with("cpu")
    backend.module.eval.assert_called_once_with()
