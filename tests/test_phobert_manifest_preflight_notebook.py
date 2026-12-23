"""Observed production failures and persisted notebook-output regression."""
import builtins
import json
from pathlib import Path

import pytest

from notebooks.phobert_manifest_preflight_view import run_walkthrough

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_manifest_preflight_offline.ipynb"
EXPECTED = {
    "duplicate_key": ("ValueError", "Duplicate JSON key"),
    "nan": ("ValueError", "Non-standard JSON constant NaN"),
    "root_array": ("ValueError", "must be a JSON object"),
    "wrong_architecture": ("ValueError", "Custom architecture"),
    "wrong_label_order": ("ValueError", "label_order must"),
    "missing_checkpoint": ("FileNotFoundError", "absent.bin"),
    "missing_backbone": ("FileNotFoundError", "absent-backbone"),
    "missing_tokenizer": ("FileNotFoundError", "absent-tokenizer"),
    "architecture_before_label": ("ValueError", "Custom architecture"),
    "label_before_resource": ("ValueError", "label_order must"),
    "checkpoint_before_backbone": ("FileNotFoundError", "absent.bin"),
    "valid_metadata_control": ("BackendImportSentinel", "Stopped before backend import: torch"),
}


def assert_rows(rows):
    assert len(rows) == len(EXPECTED) == 12
    assert [row["case"] for row in rows] == list(EXPECTED)
    for row in rows:
        error, fragment = EXPECTED[row["case"]]
        assert row["exception_class"] == error
        assert fragment in row["message"]
        control = row["case"] == "valid_metadata_control"
        assert row["import_attempts"] == int(control)
        assert row["import_names"] == ("torch" if control else "")
        assert row["backend_calls"] == row["network_attempts"] == 0
        assert row["fixture_unchanged"] is True
        assert row["fixture_sha256_before"] == row["fixture_sha256_after"]
        assert len(row["fixture_sha256_before"]) == 64
        assert row["review_status"] == "not_reviewed"
        assert row["load_success"] is row["inference_success"] is False


def test_production_cases_and_fixture_integrity():
    original_import = builtins.__import__
    first = run_walkthrough().to_dict("records")
    second = run_walkthrough().to_dict("records")
    assert_rows(first)
    assert first == second
    assert builtins.__import__ is original_import


def test_saved_actual_output_matches_fresh_production_table():
    notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    observed = []
    for cell in notebook["cells"]:
        if cell["cell_type"] != "code":
            continue
        assert cell["execution_count"] is not None
        for output in cell.get("outputs", []):
            assert output["output_type"] != "error"
            text = output.get("text", "")
            if isinstance(text, list):
                text = "".join(text)
            observed.extend(json.loads(line.removeprefix("PREFLIGHT_ROWS="))
                            for line in text.splitlines() if line.startswith("PREFLIGHT_ROWS="))
    assert len(observed) == 1
    assert_rows(observed[0])
    assert observed[0] == run_walkthrough().to_dict("records")


@pytest.mark.parametrize("name", ["notebooks/phobert_manifest_preflight_view.py",
                                  "src/routers/phobert_checkpoint.py"])
def test_readme_local_links_exist(name):
    assert (ROOT / name).is_file()
