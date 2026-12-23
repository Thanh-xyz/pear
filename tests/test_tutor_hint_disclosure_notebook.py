"""Offline notebook contract; synthetic evidence is never a rubric verdict."""
from copy import deepcopy
from pathlib import Path
import socket

import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/tutor_hint_disclosure_offline.ipynb"


@pytest.fixture
def view(tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("Offline notebook attempted network access")

    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    namespace = {"__name__": "__notebook_test__"}
    # Execute export too, with its report root isolated from production artifacts.
    namespace['REPORT_ROOT'] = tmp_path
    for cell in notebook.cells:
        if cell.cell_type == "code":
            exec(compile(cell.source, str(NOTEBOOK), "exec"), namespace)
    namespace["_notebook"] = notebook
    namespace["_tmp_path"] = tmp_path
    return namespace


def test_shared_triage_fixture_and_counts(view):
    from eval.tutor_hint_disclosure import triage_tutor_hint_disclosure
    assert view["triage_tutor_hint_disclosure"] is triage_tutor_hint_disclosure
    assert view["triage"] == triage_tutor_hint_disclosure(view["trusted_original"])
    assert view["coverage"]["count"].tolist() == [7, 6, 4, 2, 1, 2, 3]
    assert view["records"]["status"].tolist() == [
        "scanned", "out_of_scope", "unknown", "unsupported", "scanned", "scanned", "scanned"]
    assert view["packet"] == view["trusted_original"]
    assert view["records"]["review_status"].eq("not_reviewed").all()
    assert view["findings"]["review_status"].eq("not_reviewed").all()
    assert view["limitations"]["n_findings"].eq(0).all()
    assert view["samples"][5]["gold_answer"] == "1/2"
    assert view["samples"][5]["response"] == "Kết quả là 0.5."


def test_span_provenance_unicode_and_question_candidate(view):
    checks = view["span_checks"]
    assert checks["slice_ok"].all()
    assert (checks["response_slice"] == checks["matched_text"]).all()
    assert (checks["utf8_byte_start"] > checks["start"]).any()
    assert checks["present_in_question"].tolist() == [False, False, True]
    assert checks["packet_hash"].eq(view["packet"]["packet_hash"]).all()
    for row in checks.to_dict("records"):
        payload = view["payloads"][(row["config"], row["id"], row["mode"], row["payload_hash"])]
        assert payload["response"][row["start"]:row["end"]] == row["matched_text"]


def test_filters_all_empty_and_invalid(view):
    frame, choose = view["records"], view["filter_records"]
    original = frame.copy(deep=True)
    assert len(choose(frame)) == 7
    assert len(choose(frame, "scanned", "hint")) == 4
    assert len(choose(frame, "unknown", "hint")) == 1
    assert len(choose(frame, mode="full")) == 1
    assert choose(frame, "unsupported", "full").empty
    with pytest.raises(ValueError):
        choose(frame, "PASS")
    with pytest.raises(ValueError):
        choose(frame, mode="invalid")
    assert frame.equals(original)


def test_exports_separate_unchanged_evidence(view):
    from types import SimpleNamespace
    import json

    before = deepcopy(view["packet"])
    destination = view["_tmp_path"] / "new-run"
    view["new_report_run"] = lambda *a, **k: SimpleNamespace(artifact_dir=destination)
    view["ROOT"] = view["_tmp_path"]
    view["REPORT_ROOT"] = view["_tmp_path"]
    for cell in view["_notebook"].cells:
        if cell.cell_type == "code" and "run = new_report_run(" in cell.source:
            exec(compile(cell.source, str(NOTEBOOK), "exec"), view)
    manifest = json.loads((destination / "manifest.json").read_text())
    result = json.loads((destination / "triage.json").read_text())
    assert manifest["judge_called"] is False
    assert manifest["rubric_scoring_performed"] is False
    assert manifest["review_status"] == "not_reviewed"
    assert "scores" not in result
    assert view["packet"] == before
    assert result == view["triage"]
    assert set(p.name for p in destination.iterdir()) == {
        "manifest.json", "triage.json", "span_checks.json", "coverage.csv"}
