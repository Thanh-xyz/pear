"""Hợp đồng brief/kết quả cho coordinator HMS và worker OpenCode."""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from src import worker_brief as wb


ROOT = Path(__file__).resolve().parents[1]


def _valid_result(**overrides):
    payload = {
        "task_id": "T1",
        "role": "qa_reviewer",
        "status": "completed",
        "verdict": "PASS",
        "summary_vi": "Rà xong phần validate, không thấy lỗi đúng/sai.",
        "proposal_vi": "Giữ nguyên; thêm test biên nếu mở rộng schema.",
        "files_changed": [],
        "evidence": ["pytest tests/test_worker_brief.py -q -> 12 passed"],
        "risks": ["chưa kiểm tải lớn"],
        "next_step_vi": "Tích hợp và cập nhật progress",
        "templates_delta": {
            "task_id": "T1",
            "week": "week02",
            "state": "TODO → DONE",
            "done": "kiểm schema",
            "pending": "không",
            "numbers": "12 test, 0 lỗi",
            "evidence": "artifact/T1/result.json",
        },
    }
    payload.update(overrides)
    return payload


def test_brief_contains_hash_scope_and_json_contract_without_file_body():
    brief = wb.build_brief(
        task_id="T1",
        role="data_engineer",
        objective="Kiểm grouped split",
        files=["src/worker_brief.py"],
        acceptance=["pytest tests/test_worker_brief.py PASS"],
        week="week03",
    )
    assert "T1" in brief and "data_engineer" in brief
    assert wb.sha256_file(ROOT / "src/worker_brief.py")[:16] in brief
    assert "docs/templates/weeks/week03.md" in brief
    assert ".venv/bin/python" in brief
    assert wb.SUMMARY_MAX_CHARS and str(wb.SUMMARY_MAX_CHARS) in brief
    # Không nhúng thân file: brief phải nhỏ hơn chính file nguồn.
    assert len(brief) < (ROOT / "src/worker_brief.py").stat().st_size


def test_brief_marks_missing_context_file():
    brief = wb.build_brief(
        task_id="T2", role="qa_reviewer", objective="x", files=["src/khong_ton_tai.py"]
    )
    assert "KHÔNG" in brief


def test_read_only_roles_get_read_only_scope():
    for role in ("qa_reviewer", "math_reviewer", "research_reader"):
        brief = wb.build_brief(task_id="T", role=role, objective="x")
        assert "Read-only" in brief or "Không được ghi file" in brief


def test_named_files_are_granted_write_scope():
    """Regression for 2026-12-15: workers returned patches because the role
    default scope excluded the files named with --file."""
    brief = wb.build_brief(
        task_id="T", role="model_engineer", objective="x",
        files=["scripts/run_cascade.py", "tests/test_run_cascade.py"],
    )
    scope = brief.split("## Phạm vi ghi")[1].split("## ")[0]
    assert "`scripts/run_cascade.py`" in scope
    assert "`tests/test_run_cascade.py`" in scope


def test_read_only_role_ignores_named_files():
    """Read-only roles must never gain write scope from --file."""
    brief = wb.build_brief(
        task_id="T", role="qa_reviewer", objective="x",
        files=["scripts/run_cascade.py"],
    )
    scope = brief.split("## Phạm vi ghi")[1].split("## ")[0]
    assert "scripts/run_cascade.py" not in scope
    assert "Read-only" in scope


def test_unknown_role_rejected():
    with pytest.raises(ValueError):
        wb.build_brief(task_id="T", role="khong_co", objective="x")


def test_valid_result_passes():
    assert wb.validate_result(_valid_result()) == []


@pytest.mark.parametrize("missing", wb.REQUIRED_RESULT_FIELDS)
def test_missing_field_detected(missing):
    payload = _valid_result()
    payload.pop(missing)
    assert any(missing in issue for issue in wb.validate_result(payload))


def test_long_summary_rejected():
    payload = _valid_result(summary_vi="x" * (wb.SUMMARY_MAX_CHARS + 1))
    assert any("summary_vi quá dài" in issue for issue in wb.validate_result(payload))


def test_worker_cannot_write_shared_tracking():
    payload = _valid_result(files_changed=["docs/templates/progress.md"])
    assert any("tracking" in issue for issue in wb.validate_result(payload))


def test_worker_cannot_write_weeks_or_agent_configs():
    payload = _valid_result(files_changed=["docs/templates/weeks/week02.md"])
    assert wb.validate_result(payload)
    payload = _valid_result(files_changed=[".opencode/agents/qa_reviewer.md"])
    assert wb.validate_result(payload)


def test_credential_like_text_rejected():
    payload = _valid_result(evidence=["Authorization: Bearer " + "a" * 20])
    assert any("credential" in issue for issue in wb.validate_result(payload))


@pytest.mark.parametrize("field", ["status", "verdict"])
def test_invalid_enum_rejected(field):
    payload = _valid_result(**{field: "khong_hop_le"})
    assert any(field in issue for issue in wb.validate_result(payload))


def test_templates_delta_fields_required():
    payload = _valid_result(templates_delta={"task_id": "T1"})
    issues = wb.validate_result(payload)
    assert sum("templates_delta thiếu" in issue for issue in issues) == len(wb.REQUIRED_DELTA_FIELDS) - 1


def test_summary_flags_conflict_and_missing():
    a = _valid_result(task_id="T1", files_changed=["src/a.py"])
    b = _valid_result(task_id="T2", files_changed=["src/a.py"])
    summary = wb.summarize_results([a, b], expected_task_ids=["T1", "T2", "T3"])
    assert summary["conflicts"] and "src/a.py" in summary["conflicts"][0]
    assert summary["missing"] == ["T3"]
    assert summary["ready_to_integrate"] is False
    text = wb.render_human_summary(summary)
    assert "Xung đột ghi file" in text and "Thiếu báo cáo" in text


def test_summary_ready_when_clean():
    summary = wb.summarize_results([_valid_result()], expected_task_ids=["T1"])
    assert summary["ready_to_integrate"] is True
    assert "có thể tích hợp" in wb.render_human_summary(summary)


def test_summary_lists_warn_separately():
    rows = [_valid_result(task_id="T1", verdict="PASS"), _valid_result(task_id="T2", verdict="WARN")]
    summary = wb.summarize_results(rows, expected_task_ids=["T1", "T2"])
    text = wb.render_human_summary(summary)
    assert "Cảnh báo (WARN): 1" in text
    assert "`T2` (qa_reviewer):" in text
    assert text.count("`T2`") == 1
    assert "✓ `T1`" in text


def test_default_artifact_dir_uses_vietnam_date():
    now = datetime(2026, 12, 14, 20, 5, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    path = wb.default_artifact_dir("T9", now=now)
    assert path.startswith("data/processed/audits/2026-12-14/")
    assert path.endswith("workers/T9")


def test_cli_validate_roundtrip(tmp_path, capsys):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(_valid_result(), ensure_ascii=False), encoding="utf-8")
    assert wb.main(["--validate", str(good)]) == 0
    assert "PASS" in capsys.readouterr().out

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(_valid_result(status="xong"), ensure_ascii=False), encoding="utf-8")
    assert wb.main(["--validate", str(bad)]) == 1


def test_cli_summarize_folder(tmp_path, capsys):
    folder = tmp_path / "workers"
    folder.mkdir()
    (folder / "T1.json").write_text(json.dumps(_valid_result(), ensure_ascii=False), encoding="utf-8")
    assert wb.main(["--summarize", str(folder)]) == 0
    assert "T1" in capsys.readouterr().out


def test_cli_summarize_recurses_into_task_folders(tmp_path, capsys):
    """Layout thật là `workers/<task_id>/result.json`, không phải thư mục phẳng."""
    root = tmp_path / "workers"
    for task_id in ("T1", "T2"):
        sub = root / task_id
        sub.mkdir(parents=True)
        payload = _valid_result(task_id=task_id, files_changed=[f"src/{task_id}.py"])
        (sub / "result.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
    assert wb.main(["--summarize", str(root)]) == 0
    out = capsys.readouterr().out
    assert "T1" in out and "T2" in out
    assert "completed=2" in out


def test_cli_summarize_skips_non_object_json(tmp_path, capsys):
    folder = tmp_path / "workers"
    folder.mkdir()
    (folder / "ok.json").write_text(json.dumps(_valid_result(), ensure_ascii=False), encoding="utf-8")
    (folder / "list.json").write_text("[]", encoding="utf-8")
    (folder / "broken.json").write_text("{khong-hop-le", encoding="utf-8")
    assert wb.main(["--summarize", str(folder)]) == 0
    captured = capsys.readouterr()
    assert "Bỏ qua" in captured.err
    assert "T1" in captured.out
