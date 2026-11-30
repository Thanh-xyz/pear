"""Đường dẫn báo cáo theo ngày Việt Nam, không ghi đè lần chạy trước."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")


@dataclass(frozen=True)
class ReportRun:
    run_id: str
    date: str
    report_path: Path
    artifact_dir: Path


def new_report_run(kind: str, *, root: Path = ROOT, now: datetime | None = None) -> ReportRun:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", kind):
        raise ValueError("Tên đợt chỉ gồm chữ thường, số và dấu gạch nối")
    now = now or datetime.now(TIMEZONE)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Thời điểm phải có múi giờ")
    local = now.astimezone(TIMEZONE)
    date = local.strftime("%Y-%m-%d")
    prefix = local.strftime("%H%M%S-%f") + "-" + kind
    root = Path(root).resolve()
    index = 1
    while True:
        run_id = prefix if index == 1 else f"{prefix}-{index:02d}"
        report = root / "docs" / date / "reports" / f"{run_id}.md"
        artifacts = root / "data" / "processed" / "audits" / date / run_id
        if not report.exists() and not artifacts.exists():
            return ReportRun(run_id, date, report, artifacts)
        index += 1
