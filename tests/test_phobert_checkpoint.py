"""Offline compatibility contract; real-torch numerical checks skip separately."""
import json
import socket
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

from src.routers.phobert import PhoBERTRouter
from src.routers.phobert_checkpoint import load_notebook_checkpoint


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("Network forbidden")
    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket, "create_connection", reject)


@pytest.fixture
def export(tmp_path):
    (tmp_path / "backbone").mkdir()
    (tmp_path / "tokenizer").mkdir()
    (tmp_path / "fold.pt").touch()
    manifest = dict(architecture="PhoBERTMultiLabelRouter", label_order=["local", "flash", "pro"],
                    checkpoint="fold.pt", backbone_dir="backbone", tokenizer_dir="tokenizer")
    (tmp_path / "phobert_checkpoint.json").write_text(json.dumps(manifest))
    return tmp_path, manifest


@pytest.mark.parametrize("field,value,message", [
    ("architecture", "unknown", "architecture"),
    ("label_order", ["pro", "flash", "local"], "label_order"),
    ("label_order", ["local", "flash"], "label_order"),
    ("backbone_dir", "remote/model", "Missing local"),
    ("tokenizer_dir", "https://example.com", "Missing local"),
    ("checkpoint", "absent.pt", "Missing local"),
])
def test_manifest_validation(export, field, value, message):
    root, manifest = export
    manifest[field] = value
    (root / "phobert_checkpoint.json").write_text(json.dumps(manifest))
    with pytest.raises((ValueError, FileNotFoundError), match=message):
        load_notebook_checkpoint(root)


def test_dispatch_cpu_eval_inference_and_metadata(export, monkeypatch):
    root, _ = export
    torch, transformers = MagicMock(), MagicMock()
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    tokenizer, model = MagicMock(), MagicMock()
    tokenizer.return_value = {"input_ids": MagicMock(), "attention_mask": MagicMock()}
    for tensor in tokenizer.return_value.values():
        tensor.cpu.return_value.numpy.return_value = np.array([[1, 1]], dtype=np.int64)
    logits = np.array([[1., 2., 3.]])
    model.return_value.logits.cpu.return_value.numpy.return_value = logits
    loader = MagicMock(return_value=(tokenizer, model, {"fold": 2, "smoke_test": True}))
    monkeypatch.setattr("src.routers.phobert_checkpoint.load_notebook_checkpoint", loader)
    router = PhoBERTRouter(model_dir=root, word_segment=False)
    np.testing.assert_allclose(router.predict_proba(["x"]), 1 / (1 + np.exp(-logits)))
    loader.assert_called_once_with(root)
    transformers.AutoModelForSequenceClassification.from_pretrained.assert_not_called()
    model.to.assert_called_once_with("cpu")
    model.eval.assert_called_once_with()
    torch.inference_mode.return_value.__enter__.assert_called_once()
    assert router.checkpoint_metadata == {"fold": 2, "smoke_test": True}


@pytest.mark.parametrize("damage", [None, "missing", "extra", "shape", "encoder_shape", "metadata"])
def test_real_torch_fake_backbone_strict_reference(export, monkeypatch, damage):
    torch = pytest.importorskip("torch", reason="Real torch absent: numerical/state_dict CPU check unverified")
    root, _ = export

    class Encoder(torch.nn.Module):
        config = SimpleNamespace(hidden_size=2)

        def __init__(self):
            super().__init__()
            self.scale = torch.nn.Parameter(torch.tensor([2., 3.]))

        def forward(self, input_ids, attention_mask):
            assert not torch.is_grad_enabled()
            assert input_ids.device.type == "cpu"
            return SimpleNamespace(last_hidden_state=input_ids.float().unsqueeze(-1) * self.scale)

    state = {"encoder.scale": torch.tensor([4., 5.]),
             "classifier.weight": torch.tensor([[1., 2.], [3., 4.], [5., 6.]]),
             "classifier.bias": torch.tensor([.1, .2, .3])}
    if damage == "missing":
        del state["encoder.scale"]
    if damage == "extra":
        state["unexpected"] = torch.zeros(1)
    if damage == "shape":
        state["classifier.weight"] = torch.zeros(2, 2)
    if damage == "encoder_shape":
        state["encoder.scale"] = torch.zeros(3)
    payload = dict(state_dict=state, model_name="never/download", fold=1, smoke_test=True)
    if damage == "metadata":
        del payload["smoke_test"]
    torch.save(payload, root / "fold.pt")
    transformers = MagicMock()
    transformers.AutoModel.from_pretrained.return_value = Encoder()
    transformers.AutoTokenizer.from_pretrained.return_value.return_value = {
        "input_ids": torch.tensor([[2, 9]]), "attention_mask": torch.ones(1, 2, dtype=torch.long)}
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    if damage:
        with pytest.raises(ValueError, match="state_dict|shape|smoke_test"):
            load_notebook_checkpoint(root)
        return
    with pytest.warns(UserWarning, match="Diagnostic smoke_test"):
        tokenizer, model, metadata = load_notebook_checkpoint(root)
    assert not model.training and not model.encoder.training
    assert all(p.device.type == "cpu" for p in model.parameters())
    assert metadata["smoke_test"] is True and metadata["fold"] == 1
    for key, tensor in state.items():
        torch.testing.assert_close(model.state_dict()[key], tensor)
    with torch.inference_mode():
        logits = model(**tokenizer(["x"])).logits
    expected = torch.tensor([[8., 10.]]) @ state["classifier.weight"].T + state["classifier.bias"]
    torch.testing.assert_close(logits, expected)
    transformers.AutoModel.from_pretrained.assert_called_once_with(str(root / "backbone"), local_files_only=True)
    transformers.AutoTokenizer.from_pretrained.assert_called_once_with(str(root / "tokenizer"), local_files_only=True)
