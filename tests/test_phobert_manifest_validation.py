"""Strict JSON boundary tests: no optional backend or network required."""
import builtins
import json
import socket
from unittest.mock import MagicMock

import pytest

from src.routers.phobert_checkpoint import MANIFEST, load_notebook_checkpoint


@pytest.fixture(autouse=True)
def offline_boundary(monkeypatch):
    original_import = builtins.__import__
    backend = MagicMock(side_effect=AssertionError("Backend import forbidden"))

    def guarded_import(name, *args, **kwargs):
        if name.split(".")[0] in {"torch", "transformers"}:
            return backend(name, *args, **kwargs)
        return original_import(name, *args, **kwargs)

    def no_network(*args, **kwargs):
        raise AssertionError("Network forbidden")

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    yield
    backend.assert_not_called()


@pytest.mark.parametrize("text,reason", [
    ("[]", "object"), ("null", "object"), ("42", "object"),
    ('"text"', "object"), ("true", "object"), ("1.5", "object"),
    ('{"architecture":"a","architecture":"a"}', "Duplicate.*architecture"),
    ('{"architecture":"a","architecture":"b"}', "Duplicate.*architecture"),
    ('{"label_order":[],"label_order":[]}', "Duplicate.*label_order"),
    *[(json.dumps({"architecture": "PhoBERTMultiLabelRouter", "label_order": ["local", "flash", "pro"]})[:-1]
       + f',"{key}":"x","{key}":"x"}}', f"Duplicate.*{key}")
      for key in ("checkpoint", "backbone_dir", "tokenizer_dir")],
    ('{"extra":{"a":1,"a":1}}', "Duplicate.*a"),
    *[(f'{{"extra":{constant}}}', "Non-standard.*" + constant)
      for constant in ("NaN", "Infinity", "-Infinity")],
    ('{"extra":[NaN]}', "Non-standard.*NaN"),
    ('{"broken":', "Invalid.*JSON"),
])
@pytest.mark.parametrize("entry_point", ["loader", "router"])
def test_bad_json_fails_before_backend(tmp_path, text, reason, entry_point):
    (tmp_path / MANIFEST).write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=reason) as error:
        if entry_point == "loader":
            load_notebook_checkpoint(tmp_path)
        else:
            from src.routers.phobert import PhoBERTRouter
            PhoBERTRouter(model_dir=tmp_path, word_segment=False).predict_proba(["x"])
    assert MANIFEST in str(error.value)


@pytest.mark.parametrize("absolute", [False, True])
def test_valid_manifest_reaches_same_weights_only_cpu_loader(tmp_path, monkeypatch, absolute):
    # Bypass this test's import guard only with explicit mocked backends.
    torch = MagicMock()
    transformers = MagicMock()
    original_import = builtins.__import__

    def mocked_import(name, *args, **kwargs):
        if name == "torch":
            return torch
        if name == "transformers":
            return transformers
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", mocked_import)
    checkpoint = tmp_path / "fold.pt"
    checkpoint.touch()
    (tmp_path / "backbone").mkdir()
    (tmp_path / "tokenizer").mkdir()
    manifest = {"architecture": "PhoBERTMultiLabelRouter", "label_order": ["local", "flash", "pro"]}
    manifest.update({key: str(tmp_path / value) if absolute else value for key, value in
                     [("checkpoint", "fold.pt"), ("backbone_dir", "backbone"), ("tokenizer_dir", "tokenizer")]})
    (tmp_path / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    # Stop immediately after torch.load: validates the unchanged deserialization boundary.
    torch.load.return_value = {}
    with pytest.raises(ValueError, match="state_dict"):
        load_notebook_checkpoint(tmp_path)
    torch.load.assert_called_once_with(str(checkpoint), map_location="cpu", weights_only=True)
    transformers.AutoModel.from_pretrained.assert_not_called()
    transformers.AutoTokenizer.from_pretrained.assert_not_called()
