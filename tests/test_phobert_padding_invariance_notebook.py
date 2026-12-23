"""AP412: observed production feed, ID pairing, sensitivity and reversible injection."""
import builtins
import json
from pathlib import Path
import socket
import sys
from types import ModuleType
from unittest.mock import patch

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

from notebooks.phobert_padding_invariance_view import offline_modules, run_demo, select_rows
from src.routers.phobert import PhoBERTRouter


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_padding_invariance_offline.ipynb"


def test_real_adapter_capture_id_pairing_and_controls(tmp_path):
    with patch.object(PhoBERTRouter, "_load_onnx_logits_fn",
                      autospec=True, side_effect=PhoBERTRouter._load_onnx_logits_fn) as loader:
        result = run_demo(tmp_path)
    assert loader.call_count == 1
    assert result["metadata"]["n_session_calls"] == 11
    assert result["pretrained"] == [{"local_files_only": True}]
    assert result["providers"] == [["CPUExecutionProvider"]]
    assert len(result["rows"]) == 28
    assert set(result["rows"].review_status) == {"not_reviewed"}
    assert len(result["encoded"]) == len(result["captures"]) == 11
    for encoded, captured in zip(result["encoded"], result["captures"]):
        assert set(captured["feed"]) == {"input_ids", "attention_mask"}
        for name, values in encoded.items():
            np.testing.assert_array_equal(values, captured["feed"][name])
            assert captured["feed"][name].dtype == np.int64
    rows = result["rows"]
    short = select_rows(rows, id="short").set_index("condition")
    assert short.loc["solo", "input_ids"] == [1, 2]
    assert short.loc["batch4", "input_ids"] == [1, 2, 17, 17, 17, 17]
    assert short.loc["pad_changed", "input_ids"] == [1, 2, 97, 97, 97, 97]
    assert short.loc["batch4", "attention_mask"] == [1, 1, 0, 0, 0, 0]
    assert short.loc["batch4", "valid_tokens"] == 2
    assert short.loc["batch4", "pad_positions"] == [2, 3, 4, 5]
    compare = result["comparisons"]
    invariant = compare[compare.condition.isin(["batch2", "batch4", "reordered", "pad_changed"])]
    assert len(invariant) == 16
    assert (invariant.filter(like="max_abs_delta") == 0).all().all()
    attended = select_rows(compare, condition="attended_changed").set_index("id")
    assert attended.loc["short", "max_abs_delta_logits"] > 0
    assert attended.loc["short", "max_abs_delta_probability"] > 0
    assert (attended.drop(index="short").filter(like="max_abs_delta") == 0).all().all()
    ignored = select_rows(compare, condition="ignored_mask").set_index("id")
    assert (ignored.loc[["short", "tiny", "medium"], "max_abs_delta_probability"] > 0).all()
    assert ignored.loc["long", "max_abs_delta_probability"] == 0
    # Independent oracle anchor: short sum=3, not a constant fixture backend.
    np.testing.assert_allclose(short.loc["solo", "logits"], [.3, -.3, -.7])
    np.testing.assert_allclose(short.loc["solo", "probability"], 1 / (1 + np.exp(-np.array([.3, -.3, -.7]))))
    assert not list(tmp_path.iterdir())  # sentinel checkpoint cleaned up


@pytest.mark.parametrize("preexisting", [False, True])
def test_modules_restored_after_repeat_and_loader_exception(tmp_path, monkeypatch, preexisting):
    for name in ("transformers", "onnxruntime"):
        if preexisting:
            monkeypatch.setitem(sys.modules, name, ModuleType(name))
        else:
            monkeypatch.delitem(sys.modules, name, raising=False)
    before = {name: sys.modules.get(name) for name in ("transformers", "onnxruntime")}
    original_import, original_connect = builtins.__import__, socket.socket.connect
    for _ in range(2):
        assert run_demo(tmp_path)["metadata"]["modules_restored"]
        assert {n: sys.modules.get(n) for n in before} == before
    with patch.object(PhoBERTRouter, "predict_proba", side_effect=RuntimeError("injected")):
        with pytest.raises(RuntimeError, match="injected"):
            run_demo(tmp_path)
    assert {n: sys.modules.get(n) for n in before} == before
    assert builtins.__import__ is original_import
    assert socket.socket.connect is original_connect
    assert not list(tmp_path.iterdir())


def test_offline_guard_and_exception_cleanup():
    fake = {n: ModuleType(n) for n in ("transformers", "onnxruntime")}
    with offline_modules(fake):
        for name in ("torch", "onnx", "huggingface_hub"):
            with pytest.raises(AssertionError, match="forbidden"):
                __import__(name)
        with pytest.raises(AssertionError, match="Network forbidden"):
            socket.create_connection(("example.invalid", 443))


def test_clean_kernel_and_saved_outputs():
    saved = nbformat.read(NOTEBOOK, as_version=4)
    executed = NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                              kernel_name="python3",
                              resources={"metadata": {"path": str(ROOT)}}).execute()
    for nb in (saved, executed):
        code = [c for c in nb.cells if c.cell_type == "code"]
        assert len(code) == 3
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == "error" for o in outputs)
        assert sum("text/html" in o.get("data", {}) for o in outputs) == 3
        text = json.dumps(outputs)
        for marker in ("input_ids", "attention_mask", "PAD (ignored)", "not_reviewed",
                       "fixture_sha256", "source_sha256", "16/16", "unknown"):
            assert marker in text
        assert "checkpoint_cpu_latency_ms" in text
    assert select_rows(run_demo()["rows"], id="unknown").empty
