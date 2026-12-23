"""Explicit offline loader for the Kaggle notebook's encoder + CLS head."""
from __future__ import annotations

import json
from itertools import chain
from pathlib import Path
from types import SimpleNamespace
import warnings

MANIFEST = "phobert_checkpoint.json"
LABEL_ORDER = ["local", "flash", "pro"]


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"Non-standard JSON constant {value}")


def _read_manifest(path):
    text = path.read_text(encoding="utf-8")
    try:
        manifest = json.loads(text, object_pairs_hook=_unique_object,
                              parse_constant=_reject_constant)
    except ValueError as error:
        raise ValueError(f"Invalid checkpoint manifest JSON {path}: {error}") from error
    if not isinstance(manifest, dict):
        raise ValueError(f"Checkpoint manifest {path} must be a JSON object")
    return manifest


def _local(root, value, directory):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Checkpoint requires explicit local paths")
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = root / path
    if not (path.is_dir() if directory else path.is_file()):
        raise FileNotFoundError(f"Missing local resource: {path}")
    return path


def load_notebook_checkpoint(directory):
    """Return tokenizer, model, metadata without resolving model_name remotely."""
    root = Path(directory)
    manifest = _read_manifest(root / MANIFEST)
    if manifest.get("architecture") != "PhoBERTMultiLabelRouter":
        raise ValueError("Custom architecture must be PhoBERTMultiLabelRouter")
    if manifest.get("label_order") != LABEL_ORDER:
        raise ValueError("label_order must be local/flash/pro")
    checkpoint = _local(root, manifest.get("checkpoint"), False)
    backbone = _local(root, manifest.get("backbone_dir"), True)
    tokenizer_dir = _local(root, manifest.get("tokenizer_dir"), True)
    import torch
    from transformers import AutoModel, AutoTokenizer

    # No unsafe pickle fallback on older torch versions.
    payload = torch.load(str(checkpoint), map_location="cpu", weights_only=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("state_dict"), dict):
        raise ValueError("Notebook checkpoint requires state_dict mapping")
    if not isinstance(payload.get("model_name"), str):
        raise ValueError("Notebook checkpoint requires model_name provenance")
    if type(payload.get("smoke_test")) is not bool or type(payload.get("fold")) is not int:
        raise ValueError("Notebook checkpoint requires boolean smoke_test and integer fold")
    if payload["fold"] < 0:
        raise ValueError("Notebook checkpoint requires non-negative fold")
    state = payload["state_dict"]
    # Validate every parameter/buffer before constructing or mutating a model.
    # isfinite also accepts integral tensors (e.g. encoder position buffers).
    for key, value in state.items():
        if not torch.is_tensor(value):
            raise ValueError(f"state_dict entry {key!r} must be a tensor")
        # Even zero-imaginary complex tensors have an incompatible dtype:
        # load_state_dict may otherwise silently discard their imaginary part.
        if torch.is_complex(value):
            raise ValueError(f"state_dict entry {key!r} must not be a complex tensor")
        if not torch.isfinite(value).all().item():
            raise ValueError(f"state_dict entry {key!r} contains non-finite values")
    encoder = AutoModel.from_pretrained(str(backbone), local_files_only=True)
    hidden = encoder.config.hidden_size
    for key, shape in (("classifier.weight", (3, hidden)), ("classifier.bias", (3,))):
        if key not in state or tuple(state[key].shape) != shape:
            raise ValueError(f"{key} must have shape {shape}: three outputs local/flash/pro")

    class NotebookRouter(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = encoder
            self.dropout = torch.nn.Dropout(0.2)
            self.classifier = torch.nn.Linear(hidden, 3)

        def forward(self, input_ids, attention_mask):
            output = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
            return SimpleNamespace(logits=self.classifier(self.dropout(output.last_hidden_state[:, 0, :])))

    model = NotebookRouter()
    try:
        model.load_state_dict(state, strict=True)
    except RuntimeError as error:
        raise ValueError(f"Custom state_dict incompatible: {error}") from error
    model.to("cpu")
    # Copying finite source tensors into narrower destination dtypes can overflow.
    # Inspect the actual CPU parameters and buffers, not the checkpoint tensors;
    # named_buffers also covers non-persistent buffers absent from state_dict().
    for key, value in chain(model.named_parameters(), model.named_buffers()):
        if not torch.isfinite(value).all().item():
            raise ValueError(f"Loaded model state {key!r} contains non-finite values after CPU conversion")
    model.eval()
    tokenizer = AutoTokenizer.from_pretrained(str(tokenizer_dir), local_files_only=True)
    metadata = {key: value for key, value in payload.items() if key != "state_dict"}
    metadata["label_order"] = list(LABEL_ORDER)
    if payload["smoke_test"]:
        warnings.warn("Diagnostic smoke_test checkpoint: not an accepted production router", UserWarning, stacklevel=2)
    return tokenizer, model, metadata
