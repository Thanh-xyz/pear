"""Synthetic, offline observation of the production manifest validation boundary.

No validation policy lives here: every case calls load_notebook_checkpoint.
The import sentinel deliberately prevents deserialization, even for the control.
"""
from __future__ import annotations

import builtins
import hashlib
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pandas as pd

from src.routers.phobert_checkpoint import MANIFEST, load_notebook_checkpoint

SEED = 0  # deterministic fixtures; no random sampling
CASE_NAMES = (
    "duplicate_key", "nan", "root_array", "wrong_architecture", "wrong_label_order",
    "missing_checkpoint", "missing_backbone", "missing_tokenizer",
    "architecture_before_label", "label_before_resource", "checkpoint_before_backbone",
    "valid_metadata_control",
)


class BackendImportSentinel(RuntimeError):
    """Reachability marker, NOT a successful checkpoint load."""


def _snapshot(root):
    """Include directory entries and exact file bytes, not just manifest bytes."""
    entries = {}
    for path in sorted(root.rglob("*")):
        entries[path.relative_to(root).as_posix()] = (
            "directory" if path.is_dir() else hashlib.sha256(path.read_bytes()).hexdigest()
        )
    digest = hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()
    return digest


def _write_fixture(root, case):
    # Clearly non-checkpoint bytes: never passed to torch.load.
    (root / "placeholder.bin").write_bytes(b"SYNTHETIC NOT A CHECKPOINT\n")
    (root / "backbone").mkdir()
    (root / "tokenizer").mkdir()
    manifest = {
        "architecture": "PhoBERTMultiLabelRouter",
        "label_order": ["local", "flash", "pro"],
        "checkpoint": "placeholder.bin", "backbone_dir": "backbone",
        "tokenizer_dir": "tokenizer",
    }
    if case in {"wrong_architecture", "architecture_before_label"}:
        manifest["architecture"] = "NotPhoBERT"
    if case in {"wrong_label_order", "architecture_before_label", "label_before_resource"}:
        manifest["label_order"] = ["pro", "flash", "local"]
    if case in {"missing_checkpoint", "label_before_resource", "checkpoint_before_backbone"}:
        manifest["checkpoint"] = "absent.bin"
    if case in {"missing_backbone", "checkpoint_before_backbone"}:
        manifest["backbone_dir"] = "absent-backbone"
    if case == "missing_tokenizer":
        manifest["tokenizer_dir"] = "absent-tokenizer"
    text = json.dumps(manifest, sort_keys=True)
    if case == "duplicate_key":
        text = text[:-1] + ',"architecture":"PhoBERTMultiLabelRouter"}'
    elif case == "nan":
        text = text[:-1] + ',"extra":NaN}'
    elif case == "root_array":
        text = "[]"
    (root / MANIFEST).write_text(text, encoding="utf-8")


def run_walkthrough():
    """Return one observed row per isolated TemporaryDirectory fixture.

    import_attempts counts intercepted torch/transformers imports (including
    cached-import attempts). backend_calls counts actual imports delegated to
    those packages: always zero because the sentinel stops before delegation.
    network_attempts counts blocked socket/DNS entry points. Patches are scoped
    and restored; this synchronous demonstration is not a security sandbox.
    """
    rows = []
    original_import = builtins.__import__
    for case in CASE_NAMES:
        with TemporaryDirectory(prefix="phobert-preflight-") as directory:
            root = Path(directory)
            _write_fixture(root, case)
            before = _snapshot(root)
            imports = []
            network = []
            backend_calls = []

            def guarded_import(name, *args, **kwargs):
                if name.split(".")[0] in {"torch", "transformers"}:
                    imports.append(name)
                    raise BackendImportSentinel("Stopped before backend import: " + name)
                return original_import(name, *args, **kwargs)

            def no_network(*args, **kwargs):
                network.append("blocked")
                raise AssertionError("Network forbidden in synthetic preflight")

            error_class, message = "none", "Loader unexpectedly returned"
            with patch("builtins.__import__", guarded_import), \
                    patch.object(socket.socket, "connect", no_network), \
                    patch.object(socket, "create_connection", no_network), \
                    patch.object(socket, "getaddrinfo", no_network):
                try:
                    load_notebook_checkpoint(root)
                except Exception as error:
                    error_class = type(error).__name__
                    message = str(error).replace(str(root), "<fixture>")
            after = _snapshot(root)
            rows.append({
                "case": case, "exception_class": error_class, "message": message,
                "import_attempts": len(imports), "import_names": ",".join(imports),
                "backend_calls": len(backend_calls), "network_attempts": len(network),
                "fixture_sha256_before": before, "fixture_sha256_after": after,
                "fixture_unchanged": before == after, "review_status": "not_reviewed",
                "load_success": False, "inference_success": False,
            })
    return pd.DataFrame(rows)
