from datetime import datetime, timezone

import pytest

from src.reporting import new_report_run


def test_reporting_uses_vietnam_date_and_time_order(tmp_path):
    now = datetime(2026, 11, 28, 18, 2, 3, 123456, tzinfo=timezone.utc)
    run = new_report_run("data-audit", root=tmp_path, now=now)
    assert run.date == "2026-11-29"
    assert run.run_id == "010203-123456-data-audit"
    assert run.report_path == tmp_path / "docs/2026-11-29/reports/010203-123456-data-audit.md"
    assert run.artifact_dir == tmp_path / "data/processed/audits/2026-11-29/010203-123456-data-audit"
    assert not run.report_path.exists()


def test_reporting_does_not_overwrite_previous_run(tmp_path):
    now = datetime(2026, 11, 29, 1, tzinfo=timezone.utc)
    first = new_report_run("data-audit", root=tmp_path, now=now)
    first.report_path.parent.mkdir(parents=True)
    first.report_path.write_text("keep")
    second = new_report_run("data-audit", root=tmp_path, now=now)
    assert second.run_id.endswith("-02")
    second.artifact_dir.mkdir(parents=True)
    third = new_report_run("data-audit", root=tmp_path, now=now)
    assert third.run_id.endswith("-03")
    assert first.report_path.read_text() == "keep"


@pytest.mark.parametrize("kind", ["../private", "Data Audit", "", "a/b"])
def test_reporting_rejects_unsafe_names(tmp_path, kind):
    with pytest.raises(ValueError):
        new_report_run(kind, root=tmp_path)


def test_reporting_rejects_ambiguous_naive_time(tmp_path):
    with pytest.raises(ValueError):
        new_report_run("audit", root=tmp_path, now=datetime(2026, 11, 29))
