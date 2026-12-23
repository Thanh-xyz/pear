"""End-to-end checks confined to pytest scratch roots."""

import importlib
import json
from pathlib import Path

import pytest

from examples import report_reconciliation_offline as example
from scripts.check_report_numbers import run_report_check


def test_walkthrough_pass_negative_control_and_pending(tmp_path):
    root = tmp_path / "scratch"
    checks = example.run_walkthrough(root)
    clean, tampered, strict = (checks[key] for key in ("clean", "tampered", "strict"))
    assert clean["overall_status"] == "PASS"
    assert clean["reconciliation"]["checked_count"] == 8
    assert clean["reconciliation"]["mismatch_count"] == 0
    assert clean["reconciliation"]["error_count"] == 0
    assert tampered["overall_status"] == "FAIL"
    assert tampered["reconciliation"]["mismatch_count"] == 1
    assert "number_mismatch" in tampered["blocking_issues"]
    mismatch = tampered["reconciliation"]["mismatches"][0]
    assert mismatch["expected"] == 75
    assert mismatch["actual"] == 76
    assert strict["overall_status"] == "FAIL"
    assert strict["blocking_issues"] == ["pending_or_todo_remaining"]
    for check in checks.values():
        assert check["pending"]["total"] == 6
    for report in example.REPORTS:
        text = (root / report).read_text(encoding="utf-8")
        assert text.count(example.PENDING) == 3
        assert "75.00%" in text
        assert "76.00%" not in text
        assert "3.000s" in text
        assert "3.000 s" not in text
    telemetry = json.loads((root / "report/results/telemetry.json").read_text())
    assert all(value is None for value in telemetry["heldout"].values())
    assert run_report_check(root)["overall_status"] == "PASS"
    assert json.loads((root / "walkthrough_checks.json").read_text()) == checks


@pytest.mark.parametrize("report", example.REPORTS)
@pytest.mark.parametrize("before,after", [
    ("75.00%", "76.00%"), ("0.1000", "0.2000"), ("3.000s", "4.000s"),
])
def test_each_metric_is_reconciled_in_each_document(tmp_path, report, before, after):
    root = example.create_example(tmp_path / "scratch")
    path = root / report
    text = path.read_text(encoding="utf-8")
    assert text.count(before) == 1
    path.write_text(text.replace(before, after, 1), encoding="utf-8")
    result = run_report_check(root)
    assert result["overall_status"] == "FAIL"
    assert result["reconciliation"]["checked_count"] == 8
    assert result["reconciliation"]["mismatch_count"] == 1
    assert result["reconciliation"]["error_count"] == 0


def test_existing_root_refused_without_changes(tmp_path):
    sentinel = tmp_path / "draft.md"
    sentinel.write_text("do not touch", encoding="utf-8")
    with pytest.raises(FileExistsError):
        example.create_example(tmp_path)
    assert sentinel.read_text() == "do not touch"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["draft.md"]


def test_import_is_inert(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("import must not create artifacts or run checks")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "mkdir", forbidden)
        patch.setattr(Path, "write_text", forbidden)
        patch.setattr(example.pd.DataFrame, "to_csv", forbidden)
        patch.setattr("scripts.check_report_numbers.run_report_check", forbidden)
        importlib.reload(example)
    # Restore the binding imported during reload for later test runs.
    importlib.reload(example)
