"""Synthetic-only AP700 regression, including actual fresh-kernel outputs."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks import llm_fewshot_snapshot_audit_view as view

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/llm_fewshot_snapshot_audit_offline.ipynb"


def test_byte_gate_before_parse_or_validator(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("digest failure must not parse or audit")
    monkeypatch.setattr(view.json, "loads", forbidden)
    monkeypatch.setattr(view, "validate_examples", forbidden)
    result = view.audit_snapshot_bytes(b"not JSON", [], {"sha256": "0" * 64})
    assert result["byte_status"] == "digest_mismatch"
    assert result["parse_status"] == "not_parsed" and result["audit"] is None


def test_counts_ap054_delegation_and_no_mutation(monkeypatch):
    cases = view.make_cases()
    before = deepcopy(cases)
    calls = []
    original = view.validate_examples
    def spy(records, examples, *, snapshot):
        saved = deepcopy((records, examples, snapshot))
        result = original(records, examples, snapshot=snapshot)
        assert saved == (records, examples, snapshot)
        calls.append(result)
        return result
    def forbidden(*args, **kwargs):
        pytest.fail("network/client forbidden")
    monkeypatch.setattr(view, "validate_examples", spy)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr("src.routers.llm_router._default_client_factory", forbidden)
    result = view.build_walkthrough(cases)
    assert cases == before and len(calls) == 5
    summary = result["summary"].set_index("case")
    assert summary.records_status.tolist() == ["PASS", "FAIL", "FAIL", "FAIL", "not_run", "FAIL"]
    assert summary.n_findings.dropna().tolist() == [0, 1, 1, 1, 2]
    assert summary.n_affected_ids.dropna().tolist() == [0, 1, 1, 1, 1]
    assert summary.loc["digest_mismatch", "parse_status"] == "not_parsed"
    assert result["findings"].code.tolist() == ["duplicate_snapshot_id", "not_train", "question_mismatch", "not_train", "question_mismatch"]
    assert result["difficulty"].n_examples.tolist() == [2] * 15
    assert result["difficulty"].denominator_examples.tolist() == [6] * 15
    assert summary.loc["control", "n_records"] == 7
    rows = view.filter_examples(result["examples"])
    assert len(rows) == 6 and set(rows.review_status) == {"not_reviewed"}
    assert rows.snapshot_matches.tolist() == [1] * 6
    assert rows.split.tolist() == ["train"] * 6
    rows.loc[:, "review_status"] = "changed"
    assert set(result["examples"].review_status) == {"not_reviewed"}
    assert view.filter_examples(result["examples"], example_id="absent").empty
    gap = view.records_only_counterexample()
    assert gap["status"] == "PASS" and gap["snapshot_digest_verified"] is False


def test_deterministic_snapshot_export(tmp_path):
    cases = view.make_cases()
    assert cases == view.make_cases()
    directory = tmp_path / "snapshots"
    manifest = view.export_snapshots(directory, cases)
    for filename, info in manifest["files"].items():
        assert sha256((directory / filename).read_bytes()).hexdigest() == info["actual_sha256"]
        assert (info["actual_sha256"] == info["expected_sha256"]) == (filename != "digest_mismatch.jsonl")
    assert json.loads((directory / "manifest.json").read_text()) == manifest


def test_clean_kernel_and_saved_outputs():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    executed = NotebookClient(deepcopy(notebook), timeout=180, kernel_name="python3",
                              resources={"metadata": {"path": str(ROOT)}}).execute()
    for candidate in (executed, notebook):
        cells = [c for c in candidate.cells if c.cell_type == "code"]
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == "error" for o in outputs)
        assert any("text/html" in o.get("data", {}) for o in outputs)
        text = json.dumps(outputs)
        for marker in ("digest_mismatch", "not_parsed", "not_run", "not_reviewed", "val_and_question",
                       "snapshot_digest_verified", "production provenance unverified"):
            assert marker in text
    # Compare actual fresh-kernel tables to saved tables (not just marker presence).
    tables = lambda nb: [o["data"]["text/html"] for c in nb.cells if c.cell_type == "code"
                         for o in c.outputs if "text/html" in o.get("data", {})]
    assert tables(executed) == tables(notebook)
