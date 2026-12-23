"""AP704: reconcile rendered output, real engine results and independent ledger."""
import json
from pathlib import Path
from unittest.mock import patch

import nbformat
import pytest

from notebooks.chain_response_failure_matrix_view import CASES, SENTINEL, STEPS, TEXTS
from src.chains import chain

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/chain_response_failure_matrix_offline.ipynb"


@pytest.fixture(scope="module")
def replay():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    ns = {"__name__": "ap704_test"}
    captured, calls = [], []
    real_run = chain.run_chain

    def observed(*args, **kwargs):
        result = real_run(*args, **kwargs)
        calls.append(result.to_dict())
        return result

    with patch.object(chain, "run_chain", observed), patch("IPython.display.display", captured.append):
        for i, cell in enumerate(nb.cells):
            if cell.cell_type == "code":
                exec(compile(cell.source, f"AP704-cell-{i}", "exec"), ns)
    return nb, ns, captured, calls


def test_rendered_matrix_matches_real_results_and_ledger(replay):
    nb, ns, captured, calls = replay
    assert len(calls) == len(CASES) == 35
    assert captured[0].equals(ns["matrix"])
    marker = "AP704_RENDERED_MATRIX="
    saved = [line[len(marker):] for cell in nb.cells if cell.cell_type == "code"
             for output in cell.outputs if output.output_type == "stream"
             for line in output.text.splitlines() if line.startswith(marker)]
    assert len(saved) == 1, "Run All and save actual output before testing"
    rendered = json.loads(saved[0])
    assert rendered == json.loads(ns["matrix"].to_json(orient="records", force_ascii=False))
    assert any("text/html" in o.get("data", {}) for cell in nb.cells
               if cell.cell_type == "code" for o in cell.outputs)
    for row, case, actual in zip(rendered, CASES, calls):
        key = case["case_id"]
        assert actual == ns["results"][key]
        ledger = ns["ledgers"][key]
        expected = list(STEPS) if case["config"] == "C3" else [
            "solve_zero_shot" if case["config"] == "C0" else "solve_cot"]
        if case["fault_step"]:
            expected = expected[:expected.index(case["fault_step"]) + 1]
        assert [x["step"] for x in ledger] == expected
        assert row["called_steps"] == " → ".join(expected)
        assert row["total_calls"] == actual["total_calls"] == len(ledger)
        for field in ("solved_text", "final_text", "verify_passed"):
            assert row[field] == actual[field]
        assert row["safe_error"] == actual["traces"][-1]["error"]
        assert row["review_status"] == "not_reviewed"


def test_fault_states_are_not_math_grades(replay):
    _, ns, _, _ = replay
    for case in CASES:
        result = ns["results"][case["case_id"]]
        if case["mode"] == "baseline":
            assert all(t["error"] is None for t in result["traces"])
            assert result["solved_text"] == TEXTS[1]
            continue
        step = case["fault_step"]
        error = result["traces"][-1]["error"]
        assert error
        if case["mode"] == "sensitive_object":
            assert error == f"{step}_invalid_error"
        elif case["mode"] == "sensitive_string":
            assert error == f"{step}_response_error"
        elif case["mode"] == "transport":
            assert error == f"{step}_transport_RuntimeError"
        if step == "tutor":
            assert result["solved_text"] == TEXTS[1]
            assert result["verify_passed"] is True
            assert result["final_text"] is result["tutor_mode"] is None
        elif step == "verify":
            assert result["solved_text"] == TEXTS[1]
            assert result["verify_passed"] is None
            assert result["final_text"] != TEXTS[1]
        else:
            assert result["solved_text"] is result["final_text"] is None


def test_sensitive_payload_never_exported(replay):
    nb, ns, _, _ = replay
    assert SENTINEL not in json.dumps(ns["results"], ensure_ascii=False, allow_nan=False)
    assert SENTINEL not in nbformat.writes(nb)
    for cell in nb.cells:
        if cell.cell_type == "code":
            assert cell.execution_count is not None
            assert all(o.output_type != "error" for o in cell.outputs)
