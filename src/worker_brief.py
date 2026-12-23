"""Brief giao việc và hợp đồng kết quả gọn cho worker OpenCode.

Mục tiêu: coordinator (DeepSeek HMS, quota miễn phí) không phải đọc thân file hay
báo cáo dài. Worker tự đọc ngữ cảnh, tự ghi report dài vào artifact riêng, và chỉ
trả về một JSON ngắn có giới hạn ký tự. Nhờ vậy chi phí điều phối gần như cố định
theo số worker, không theo kích thước công việc.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")

MAX_WORKERS = 3

MANDATORY_READS = (
    "AGENTS.md",
    "docs/WORKFLOW.md",
    "docs/AGENT_TEAM.md",
    "docs/templates/README.md",
    "docs/templates/progress.md",
    "docs/templates/next-steps.md",
)

RESULT_STATUSES = frozenset({"completed", "blocked", "failed", "cancelled"})
RESULT_VERDICTS = frozenset({"PASS", "WARN", "BLOCKED"})

SHARED_TRACKING = frozenset(
    {
        "AGENTS.md",
        "docs/WORKFLOW.md",
        "docs/AGENT_TEAM.md",
        "docs/templates/README.md",
        "docs/templates/progress.md",
        "docs/templates/next-steps.md",
    }
)
TRACKING_PREFIXES = ("docs/templates/weeks/", ".codex/", ".opencode/", ".agents/skills/")

SECRET_PATTERN = re.compile(
    r"(sk-[A-Za-z0-9_-]{12,}|gsk_[A-Za-z0-9_-]{12,}|AIza[A-Za-z0-9_-]{20,}"
    r"|Bearer\s+[A-Za-z0-9._-]{12,}|hms-[A-Za-z0-9]{12,})"
)

# Phạm vi ghi mặc định, khớp bảng ownership trong docs/AGENT_TEAM.md.
ROLE_WRITE_SCOPE: dict[str, tuple[str, ...]] = {
    "source_curator": ("scripts/fetch_data.py", "src/data_sources.py", "tests/", "data/raw/"),
    "data_engineer": (
        "src/data_quality.py",
        "scripts/build_dataset.py",
        "scripts/audit_dataset.py",
        "tests/",
    ),
    "math_reviewer": (),
    "notebook_analyst": ("notebooks/", "data/processed/audits/"),
    "model_engineer": ("src/llm_client.py", "src/prompts.py", "scripts/run_models.py", "tests/"),
    "qa_reviewer": (),
    "research_reader": ("docs/templates/notes/",),
    "report_writer": ("docs/",),
}

ROLE_MODE: dict[str, str] = {
    "source_curator": "writer",
    "data_engineer": "writer",
    "math_reviewer": "read_only",
    "notebook_analyst": "writer",
    "model_engineer": "writer",
    "qa_reviewer": "read_only",
    "research_reader": "read_only",
    "report_writer": "writer",
}

REQUIRED_RESULT_FIELDS = (
    "task_id",
    "role",
    "status",
    "verdict",
    "summary_vi",
    "proposal_vi",
    "files_changed",
    "evidence",
    "risks",
    "next_step_vi",
    "templates_delta",
)
REQUIRED_DELTA_FIELDS = ("task_id", "week", "state", "done", "pending", "numbers", "evidence")

SUMMARY_MAX_CHARS = 700
PROPOSAL_MAX_CHARS = 1000
SHORT_FIELD_MAX_CHARS = 400


def result_json_schema() -> dict:
    """JSON Schema của kết quả gọn, truyền cho `agy --json-schema` để ép structured output."""
    str_list = {"type": "array", "items": {"type": "string"}}
    return {
        "type": "object",
        "properties": {
            "task_id": {"type": "string"},
            "role": {"type": "string"},
            "status": {"type": "string", "enum": sorted(RESULT_STATUSES)},
            "verdict": {"type": "string", "enum": sorted(RESULT_VERDICTS)},
            "summary_vi": {"type": "string"},
            "proposal_vi": {"type": "string"},
            "files_changed": str_list,
            "evidence": str_list,
            "risks": str_list,
            "next_step_vi": {"type": "string"},
            "templates_delta": {
                "type": "object",
                "properties": {k: {"type": "string"} for k in REQUIRED_DELTA_FIELDS},
                "required": list(REQUIRED_DELTA_FIELDS),
            },
        },
        "required": list(REQUIRED_RESULT_FIELDS),
    }




def sha256_file(path: Path) -> str:
    """Trả hash SHA-256 đầy đủ của file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_fingerprint(rel_path: str, *, root: Path = ROOT) -> dict[str, object]:
    """Khai báo file ngữ cảnh bằng hash và kích thước, không dán nội dung."""
    path = Path(root) / rel_path
    if not path.is_file():
        return {"path": rel_path, "sha256": None, "bytes": None, "lines": None, "exists": False}
    data = path.read_bytes()
    return {
        "path": rel_path,
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "lines": data.count(b"\n") + (0 if data.endswith(b"\n") else 1),
        "exists": True,
    }


def load_role_description(role: str, *, root: Path = ROOT) -> str:
    """Đọc mô tả vai trò từ .codex/agents/<role>.toml nếu có."""
    role_file = Path(root) / ".codex/agents" / f"{role}.toml"
    if not role_file.is_file():
        return ""
    try:
        data = tomllib.loads(role_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return str(data.get("description", "")).strip()


def build_brief(
    *,
    task_id: str,
    role: str,
    objective: str,
    files: list[str] | None = None,
    acceptance: list[str] | None = None,
    week: str = "week02",
    artifact_dir: str | None = None,
    forbidden: list[str] | None = None,
    root: Path = ROOT,
    compact: bool = False,
    context_file: str | None = None,
) -> str:
    """Sinh brief giao việc tự chứa, đủ để worker làm mà không cần coordinator đọc file.

    ``compact=True`` (dùng cho autopilot/agy): worker KHÔNG đọc toàn bộ templates
    (~91k token mỗi lượt). Thay vào đó chỉ đọc `AGENTS.md`, file trích ngữ cảnh do
    scout chuẩn bị (``context_file``) và đúng các file của task.
    """
    if role not in ROLE_WRITE_SCOPE:
        raise ValueError(f"Vai trò không hỗ trợ: {role}. Chọn trong {sorted(ROLE_WRITE_SCOPE)}")

    mode = ROLE_MODE[role]
    scope = ROLE_WRITE_SCOPE[role]
    owns_files = list(files or [])
    acceptance_items = list(acceptance or [])
    forbidden_items = list(forbidden or [])

    if mode == "read_only":
        write_block = "- Read-only: không sửa bất kỳ file nào; chỉ trả báo cáo và đề xuất."
    elif not scope and not owns_files:
        write_block = "- Không được ghi file; chỉ trả báo cáo và đề xuất."
    else:
        # The files named on the command line are what the coordinator actually
        # wants edited. Without this union a worker silently returns a patch
        # instead of editing, because the role default rarely matches.
        granted = list(dict.fromkeys([*scope, *owns_files]))
        write_block = "- Chỉ ghi trong các tiền tố sau: " + ", ".join(f"`{p}`" for p in granted)

    fingerprints = [file_fingerprint(rel, root=root) for rel in owns_files]
    context_rows = [
        "| file | tồn tại | sha256 | bytes |",
        "|---|---|---|---|",
    ]
    for item in fingerprints:
        digest = (str(item["sha256"])[:16] + "…") if item["sha256"] else "—"
        context_rows.append(
            f"| `{item['path']}` | {'có' if item['exists'] else 'KHÔNG'} | {digest} | {item['bytes'] or '—'} |"
        )

    missing = [str(i["path"]) for i in fingerprints if not i["exists"]]
    if missing:
        context_rows.append("")
        context_rows.append("> Thiếu file: " + ", ".join(f"`{m}`" for m in missing) + " — báo BLOCKED nếu bắt buộc.")

    acceptance_block = (
        "\n".join(f"- {item}" for item in acceptance_items)
        if acceptance_items
        else "- Tự nêu tiêu chí nghiệm thu theo phạm vi nhiệm vụ và kiểm đúng tiêu chí đó."
    )
    forbidden_block = (
        "\n".join(f"- {item}" for item in forbidden_items)
        if forbidden_items
        else "- Không revert/reset/clean; không sửa file ngoài phạm vi; không gọi Git ghi."
    )

    artifact = artifact_dir or f"data/processed/audits/<YYYY-MM-DD>/<run-id>/workers/{task_id}"
    role_desc = load_role_description(role, root=root) or "(không có mô tả trong .codex/agents)"

    if compact:
        read_block = [
            "## Đọc trước (gọn — KHÔNG đọc toàn bộ docs/templates/*)",
            "- `AGENTS.md` (quy ước bắt buộc).",
        ]
        if context_file:
            read_block.append(f"- `{context_file}` (trích ngữ cảnh scout đã chuẩn bị cho task này).")
        read_block += [
            "- Chỉ các file trong bảng ngữ cảnh bên dưới; dùng `rg -n`/`sed -n` theo dòng, không đọc cả file lớn.",
            "- Không mở `docs/templates/{README,progress,next-steps}.md` hay `weeks/*.md` trừ khi brief nêu đúng mục.",
        ]
    else:
        read_block = [
            "## Đọc trước (bắt buộc, chỉ trích phần liên quan)",
            *[f"- `{p}`" for p in MANDATORY_READS],
            f"- `docs/templates/weeks/{week}.md`",
        ]

    lines = [
        f"# Giao việc `{task_id}` → vai trò `{role}` ({mode})",
        "",
        "Bạn là worker headless. Coordinator là DeepSeek HMS; ngữ cảnh của coordinator rất nhỏ,",
        "nên bạn phải tự đọc file, tự kiểm, và trả về một báo cáo ngắn theo đúng hợp đồng bên dưới.",
        "",
        f"**Mô tả vai trò:** {role_desc}",
        "",
        "## Mục tiêu",
        objective.strip(),
        "",
        *read_block,
        "",
        "## Phạm vi ghi",
        write_block,
        f"- Artifact/report dài: `{artifact}` (tạo nếu thiếu).",
        "",
        "## Ngữ cảnh kèm hash (không dán lại nội dung)",
        *context_rows,
        "",
        "## Tiêu chí nghiệm thu",
        acceptance_block,
        "",
        "## Không được làm",
        forbidden_block,
        "- Không đọc `.env`, `.secrets`, auth nội bộ hoặc in credential.",
        "- Không tự spawn subagent, không chạy daemon/cron, không push/merge.",
        "- Dùng `.venv/bin/python` cho Python của repo (`python3` hệ thống thiếu `tomli`).",
        "",
        "## Định dạng trả về (bắt buộc, đúng JSON, không kèm Markdown)",
        "Nội dung dài viết vào artifact; câu trả lời cho coordinator chỉ gồm JSON dưới đây,",
        f"giữ `summary_vi` ≤ {SUMMARY_MAX_CHARS} ký tự và `proposal_vi` ≤ {PROPOSAL_MAX_CHARS} ký tự:",
        "",
        "```json",
        json.dumps(
            {
                "task_id": task_id,
                "role": role,
                "status": "completed|blocked|failed|cancelled",
                "verdict": "PASS|WARN|BLOCKED",
                "summary_vi": "đã làm gì, kết quả định lượng, giới hạn",
                "proposal_vi": "đề xuất giải pháp/bước tiếp cụ thể cho coordinator",
                "files_changed": ["đường dẫn tương đối"],
                "evidence": ["lệnh đã chạy → kết quả"],
                "risks": ["rủi ro hoặc phần chưa kiểm"],
                "next_step_vi": "một bước kế tiếp",
                "templates_delta": {
                    "task_id": task_id,
                    "week": week,
                    "state": "trước → sau",
                    "done": "việc đã đạt",
                    "pending": "việc còn dở",
                    "numbers": "số liệu/phạm vi, unknown thay vì 0",
                    "evidence": "report/artifact/hash",
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        "```",
        "",
        "## Quy tắc tiết kiệm chi phí điều phối",
        "- Không dán nội dung file, log dài hay toàn bộ báo cáo vào câu trả lời; chỉ trích bằng chứng ngắn.",
        "- Không kể lại kế hoạch; nêu việc đã thực chạy và kết quả kiểm.",
        "- Số liệu chưa đo ghi `unknown`/`null`, không ghi `0`.",
        "",
    ]
    return "\n".join(lines)


def _is_tracking_path(rel: str) -> bool:
    if rel in SHARED_TRACKING:
        return True
    return any(rel.startswith(prefix) for prefix in TRACKING_PREFIXES)


def validate_result(payload: object) -> list[str]:
    """Kiểm hợp đồng kết quả gọn. Trả danh sách lỗi; rỗng nghĩa là đạt."""
    issues: list[str] = []
    if not isinstance(payload, dict):
        return ["Kết quả phải là một object JSON"]

    for field_name in REQUIRED_RESULT_FIELDS:
        if field_name not in payload:
            issues.append(f"thiếu trường `{field_name}`")

    status = payload.get("status")
    if status is not None and status not in RESULT_STATUSES:
        issues.append(f"status không hợp lệ: {status!r}")

    verdict = payload.get("verdict")
    if verdict is not None and verdict not in RESULT_VERDICTS:
        issues.append(f"verdict không hợp lệ: {verdict!r}")

    summary = payload.get("summary_vi")
    if isinstance(summary, str):
        if not summary.strip():
            issues.append("summary_vi rỗng")
        elif len(summary) > SUMMARY_MAX_CHARS:
            issues.append(f"summary_vi quá dài ({len(summary)} > {SUMMARY_MAX_CHARS} ký tự)")
    elif summary is not None:
        issues.append("summary_vi phải là chuỗi")

    proposal = payload.get("proposal_vi")
    if isinstance(proposal, str):
        if len(proposal) > PROPOSAL_MAX_CHARS:
            issues.append(f"proposal_vi quá dài ({len(proposal)} > {PROPOSAL_MAX_CHARS} ký tự)")
    elif proposal is not None:
        issues.append("proposal_vi phải là chuỗi")

    for list_field in ("files_changed", "evidence", "risks"):
        value = payload.get(list_field)
        if value is None:
            continue
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            issues.append(f"{list_field} phải là mảng chuỗi")

    for rel in payload.get("files_changed") or []:
        if isinstance(rel, str) and rel and _is_tracking_path(rel):
            issues.append(f"worker không được ghi file tracking/coordinator: {rel}")

    next_step = payload.get("next_step_vi")
    if isinstance(next_step, str) and len(next_step) > SHORT_FIELD_MAX_CHARS:
        issues.append("next_step_vi quá dài")

    delta = payload.get("templates_delta")
    if isinstance(delta, dict):
        for field_name in REQUIRED_DELTA_FIELDS:
            if field_name not in delta:
                issues.append(f"templates_delta thiếu `{field_name}`")
    elif delta is not None:
        issues.append("templates_delta phải là object")

    blob = json.dumps(payload, ensure_ascii=False)
    match = SECRET_PATTERN.search(blob)
    if match:
        issues.append(f"kết quả chứa chuỗi giống credential ({match.group(0)[:6]}…)")

    return issues


def summarize_results(results: list[dict], expected_task_ids: list[str] | None = None) -> dict:
    """Gộp kết quả worker thành bảng ngắn, phát hiện xung đột và thiếu báo cáo."""
    rows: list[dict] = []
    by_status: dict[str, int] = {}
    conflicts: list[str] = []
    missing: list[str] = []

    writers: dict[str, list[str]] = {}
    for item in results:
        task_id = str(item.get("task_id", ""))
        status = str(item.get("status", "unknown"))
        verdict = str(item.get("verdict", "unknown"))
        by_status[status] = by_status.get(status, 0) + 1
        issues = validate_result(item)
        rows.append(
            {
                "task_id": task_id,
                "role": str(item.get("role", "")),
                "status": status,
                "verdict": verdict,
                "files_changed": len(item.get("files_changed") or []),
                "evidence": len(item.get("evidence") or []),
                "issues": issues,
            }
        )
        for rel in item.get("files_changed") or []:
            if isinstance(rel, str):
                writers.setdefault(rel, []).append(task_id)

    for rel, owners in writers.items():
        if len(set(owners)) > 1:
            conflicts.append(f"{rel} bị ghi bởi {', '.join(sorted(set(owners)))}")

    if expected_task_ids:
        seen = {str(item.get("task_id", "")) for item in results}
        missing = [tid for tid in expected_task_ids if tid not in seen]

    invalid = [row["task_id"] for row in rows if row["issues"]]
    return {
        "total": len(rows),
        "by_status": by_status,
        "rows": rows,
        "conflicts": conflicts,
        "missing": missing,
        "invalid": invalid,
        "ready_to_integrate": not conflicts and not missing and not invalid,
    }


def render_human_summary(summary: dict, *, title: str = "Tóm tắt điều phối") -> str:
    """Trình bày kết quả gọn theo ngôn ngữ cho người đọc, không lặp báo cáo kỹ thuật."""
    lines = [f"# {title}", ""]
    counts = summary.get("by_status", {})
    if counts:
        lines.append("- Trạng thái: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    else:
        lines.append("- Chưa có worker nào trả kết quả.")

    rows = summary.get("rows", [])
    warns = [row for row in rows if row["verdict"] == "WARN"]
    if warns:
        lines.append(f"- Cảnh báo (WARN): {len(warns)}")
        for row in warns:
            lines.append(f"  - `{row['task_id']}` ({row['role']}): {row['status']}/WARN")

    for row in rows:
        if row["verdict"] == "WARN":
            continue
        mark = "✓" if row["verdict"] == "PASS" and not row["issues"] else "⚠"
        lines.append(
            f"- {mark} `{row['task_id']}` ({row['role']}): {row['status']}/{row['verdict']}"
            f", {row['files_changed']} file, {row['evidence']} bằng chứng"
        )
        for issue in row["issues"]:
            lines.append(f"  - lỗi hợp đồng: {issue}")

    if summary.get("conflicts"):
        lines.append("")
        lines.append("**Xung đột ghi file:**")
        lines.extend(f"- {item}" for item in summary["conflicts"])
    if summary.get("missing"):
        lines.append("")
        lines.append("**Thiếu báo cáo:** " + ", ".join(summary["missing"]))
    if summary.get("ready_to_integrate"):
        lines.append("")
        lines.append("Tất cả kết quả đạt hợp đồng; có thể tích hợp và cập nhật templates.")
    return "\n".join(lines)


def default_artifact_dir(task_id: str, *, now: datetime | None = None) -> str:
    """Đường dẫn artifact theo ngày Việt Nam và run id có giờ."""
    local = (now or datetime.now(TIMEZONE)).astimezone(TIMEZONE)
    return (
        f"data/processed/audits/{local:%Y-%m-%d}/"
        f"{local:%H%M%S-%f}-worker-brief/workers/{task_id}"
    )


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Brief giao việc và kiểm kết quả worker OpenCode")
    parser.add_argument("--task-id")
    parser.add_argument("--role")
    parser.add_argument("--objective")
    parser.add_argument("--objective-file")
    parser.add_argument("--week", default="week02")
    parser.add_argument("--file", action="append", default=[], help="File ngữ cảnh (repeatable)")
    parser.add_argument("--acceptance", action="append", default=[])
    parser.add_argument("--forbid", action="append", default=[])
    parser.add_argument("--artifact-dir")
    parser.add_argument("--out", help="Ghi brief ra file; mặc định in ra stdout")
    parser.add_argument("--validate", help="Kiểm một file JSON kết quả worker")
    parser.add_argument("--summarize", help="Gộp một thư mục chứa *.json kết quả worker")
    args = parser.parse_args(argv)

    if args.validate:
        path = Path(args.validate)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"KHÔNG ĐỌC ĐƯỢC: {exc}", file=sys.stderr)
            return 2
        issues = validate_result(payload)
        if issues:
            for issue in issues:
                print(f"FAIL: {issue}")
            return 1
        print("PASS: kết quả worker đúng hợp đồng")
        return 0

    if args.summarize:
        folder = Path(args.summarize)
        # Worker ghi `workers/<task_id>/result.json`; coordinator cũng có thể trỏ vào
        # thư mục phẳng. Quét đệ quy để không bỏ sót kết quả lồng một cấp.
        files = sorted(p for p in folder.rglob("*.json") if p.is_file())
        if not files:
            print("Không tìm thấy file JSON nào", file=sys.stderr)
            return 2
        results = []
        skipped: list[str] = []
        for path in files:
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                skipped.append(str(path))
                continue
            if isinstance(loaded, dict):
                results.append(loaded)
            else:
                skipped.append(str(path))
        for path in skipped:
            print(f"Bỏ qua (không phải object JSON): {path}", file=sys.stderr)
        if not results:
            print("Không có kết quả worker hợp lệ", file=sys.stderr)
            return 2
        summary = summarize_results(results)
        print(render_human_summary(summary, title=f"Tóm tắt {folder.name}"))
        return 0 if summary["ready_to_integrate"] else 1

    if not args.task_id or not args.role:
        print("ERROR: cần --task-id và --role (hoặc --validate/--summarize)", file=sys.stderr)
        return 2

    objective = args.objective or ""
    if args.objective_file:
        objective = Path(args.objective_file).read_text(encoding="utf-8")
    if not objective.strip():
        print("ERROR: cần --objective hoặc --objective-file", file=sys.stderr)
        return 2

    brief = build_brief(
        task_id=args.task_id,
        role=args.role,
        objective=objective,
        files=args.file,
        acceptance=args.acceptance,
        week=args.week,
        artifact_dir=args.artifact_dir or default_artifact_dir(args.task_id),
        forbidden=args.forbid,
    )
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(brief, encoding="utf-8")
        print(f"Đã ghi brief: {out}")
    else:
        print(brief)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
