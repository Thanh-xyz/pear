"""AP027 offline notebook integration; never read held-out data or call models."""
import hashlib
import json
import socket
from pathlib import Path

import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/49_chain_tutor_offline.ipynb"


@pytest.fixture(scope="module")
def replay():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    namespace = {"__name__": "ap027_notebook_test"}
    def deny_network(*args, **kwargs):
        raise AssertionError("Notebook must remain offline")
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(ROOT)
        patch.setattr(socket, "connect", deny_network, raising=False)
        patch.setattr(socket.socket, "connect", deny_network)
        patch.setattr(socket, "create_connection", deny_network)
        for index, cell in enumerate(nb.cells):
            if cell.cell_type == "code":
                exec(compile(cell.source, f"{NOTEBOOK.name}:cell{index}", "exec"), namespace)
    return namespace


def test_fixture_coverage_and_shared_metrics(replay):
    ns = replay
    assert len(ns["loaded"]) == 24
    assert ns["counts"].n_rows.tolist() == [4] * 6
    assert set(ns["summary"]["configs"]) == {"C0", "C1", "C2", "C2-mix", "C3"}
    total = ns["summary"]["overall"]
    assert (total["n_error"], total["n_graded"], total["n_valid"]) == (6, 12, 18)
    assert total["accuracy"] == 0.5
    assert total["mean_cost_usd"] is None
    assert total["unknown_cost_count"] == 4
    assert (total["label3_total"], total["label3_graded"], total["label3_rescue_count"]) == (18, 6, 6)
    assert ns["cost_plot"]["skipped_configs"] == ["C2", "C2-mix", "C3"]
    assert ns["verify_plot"]["total_samples"] == 18


def test_sheet_remains_unreviewed_and_fabricated_scores_separate(replay):
    ns = replay
    assert len(ns["sheet"]) == 2
    assert {row["mode"] for row in ns["sheet"]} == {"full", "hint"}
    assert all(row["review_status"] == "not_reviewed" for row in ns["sheet"])
    assert all(row[c] is None for row in ns["sheet"] for c in ns["RUBRIC_CRITERIA"])
    assert all(row["fixture_kind"] == "fabricated synthetic" for row in ns["human_fixture"])
    assert ns["parsed"]["scores"]["correctness"] == 5
    assert ns["parser_rejection"]


def test_agreement_degenerate_cases(replay):
    results = replay["agreements"]
    assert results["fabricated synthetic varied"]["n_samples"] == 4
    for name in ("empty", "one_pair", "zero_variance"):
        for stats in results[f"fabricated synthetic {name}"]["by_criterion"].values():
            assert stats["pearson"] is None
            assert stats["spearman"] is None
    assert results["fabricated synthetic empty"]["overall"]["qwk"] is None
    assert "cùng họ" in replay["SAME_FAMILY_BIAS_NOTE"]


def test_scoped_artifacts_hashes_and_figures(replay):
    ns = replay
    out = ns["OUT"]
    assert out.is_relative_to(ROOT / "data/processed/autopilot/20261222-sol2/artifacts/AP027")
    manifest = json.loads((out / "manifest.json").read_text())
    for name, digest in manifest["artifacts"].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    for name in ("accuracy_cost.png", "verify_histogram.png"):
        assert (out / name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    text = NOTEBOOK.read_text()
    for api in ("load_chain_records", "summarize_chain_logs", "export_tutor_scoring_sheet", "compute_judge_agreement"):
        assert api in text
