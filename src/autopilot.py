"""Autopilot: giao việc liên tục cho worker `agy` theo một queue đã duyệt.

Thiết kế (docs/templates/plans/autopilot.md):

* Vòng lặp này là "tay chân" xác định, không tốn token: đọc queue, chọn task sẵn sàng,
  giao tối đa ``workers`` worker qua ``scripts/worker_run.py`` (backend agy), chạy cổng
  kiểm, rồi ghi kết quả vào ``inbox.jsonl``.
* DeepSeek (coordinator) quyết định ở các mốc: duyệt queue, duyệt task nhóm B, và
  checkpoint định kỳ để đưa ``inbox`` vào templates/report (writer duy nhất của templates).
* Neon-high (planner, chỉ đọc) đổi plan văn xuôi thành queue và nạp thêm khi queue cạn.
* Agent giao tiếp qua file (hợp đồng); không có tin nhắn tự do giữa các worker.

Module này chỉ chứa logic thuần + I/O nhỏ để test được; CLI ở ``scripts/autopilot.py``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import time
from typing import Any, Iterable

from src import worker_brief as wb

ROOT = Path(__file__).resolve().parent.parent

# --------------------------------------------------------------------------- constants
CLASSES = ("A", "B", "C")  # A tự chạy, B chờ người duyệt, C không bao giờ tự chạy
WORKER_MODELS = frozenset({
    "gemini-4-hydrogen-low", "gemini-4-hydrogen-medium", "gemini-4-hydrogen-high",
    "gemini-4-hydrogen-xhigh", "gemini-4-neon-medium",
})
PLANNER_MODEL = "gemini-4-neon-high"
REVIEWER_MODEL = "gemini-4-neon-medium"
DEFAULT_WORKER_MODEL = "gemini-4-hydrogen-medium"

TASK_ID_RE = re.compile(r"^[A-Z][A-Z0-9_-]{1,31}$")
FORBIDDEN_PREFIXES = (".env", ".secrets", ".git/", ".venv/", "/")
CONTEXT_MAX_CHARS = 2500

# Lệnh kiểm được autopilot tự chạy (không shell). Lệnh khác → task phải là nhóm B.
CHECK_ALLOW = (
    re.compile(r"^\.venv/bin/python -m pytest(\s+[\w./:=\[\]-]+)*$"),
    re.compile(r"^\.venv/bin/python -m py_compile(\s+[\w./-]+)+$"),
    re.compile(r"^\.venv/bin/python -m json\.tool\s+[\w./-]+$"),
    re.compile(r"^\.venv/bin/jupyter nbconvert --to notebook --execute(\s+[\w./=-]+)+$"),
    re.compile(r"^git diff --check(\s+[\w./-]+)*$"),
)
SHELL_META = re.compile(r"[;&|<>`$\\]")

# Thay đổi trong các tiền tố này không tính là vi phạm phạm vi.
IGNORE_CHANGE_PREFIXES = (
    "data/processed/", "__pycache__/", ".pytest_cache/", ".ipynb_checkpoints/",
)

STATUS_PENDING = "pending"
STATUS_WAITING = "waiting_approval"
STATUS_RUNNING = "running"
STATUS_REVIEW = "reviewing"
STATUS_PAUSED = "paused_quota"
STATUS_DONE = "done"
STATUS_BLOCKED = "blocked"
STATUS_FAILED = "failed"
STATUS_NEVER = "manual_only"
FINAL_STATUSES = {STATUS_DONE, STATUS_BLOCKED, STATUS_FAILED, STATUS_NEVER}


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


# --------------------------------------------------------------------------- queue
@dataclass
class Task:
    id: str
    title: str
    objective: str
    role: str
    cls: str = "A"
    deps: list[str] = field(default_factory=list)
    model: str = DEFAULT_WORKER_MODEL
    effort: str = ""
    access: str = "write"
    write_scope: list[str] = field(default_factory=list)
    read_files: list[str] = field(default_factory=list)
    acceptance: list[str] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    review: bool = True
    week: str = "week08"
    priority: int = 5
    context_vi: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "Task":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        data = {k: v for k, v in d.items() if k in known}
        if "class" in d:
            data["cls"] = d["class"]
        return cls(**data)

    def to_dict(self) -> dict:
        d = {k: getattr(self, k) for k in self.__dataclass_fields__}  # type: ignore[attr-defined]
        d["class"] = d.pop("cls")
        return d


def queue_task_schema() -> dict:
    """JSON schema của một task trong queue (planner phải trả đúng dạng này)."""
    s = {"type": "string"}
    sl = {"type": "array", "items": {"type": "string"}}
    return {
        "type": "object",
        "properties": {
            "id": s, "title": s, "objective": s, "role": {"type": "string", "enum": sorted(wb.ROLE_MODE)},
            "class": {"type": "string", "enum": list(CLASSES)}, "deps": sl,
            "model": {"type": "string", "enum": sorted(WORKER_MODELS)}, "effort": s,
            "access": {"type": "string", "enum": ["read", "write"]}, "write_scope": sl,
            "read_files": sl, "acceptance": sl, "checks": sl, "review": {"type": "boolean"},
            "week": s, "priority": {"type": "integer"}, "context_vi": s,
        },
        "required": ["id", "title", "objective", "role", "class", "deps", "model", "access",
                     "write_scope", "read_files", "acceptance", "checks", "review", "week",
                     "priority", "context_vi"],
    }


def planner_result_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "task_id": {"type": "string"},
            "status": {"type": "string", "enum": sorted(wb.RESULT_STATUSES)},
            "verdict": {"type": "string", "enum": sorted(wb.RESULT_VERDICTS)},
            "summary_vi": {"type": "string"},
            "tasks": {"type": "array", "items": queue_task_schema()},
        },
        "required": ["task_id", "status", "verdict", "summary_vi", "tasks"],
    }


def _norm(p: str) -> str:
    p = p.strip()
    while p.startswith("./"):
        p = p[2:]
    return p


def paths_overlap(a: str, b: str) -> bool:
    a, b = _norm(a).rstrip("/"), _norm(b).rstrip("/")
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def scope_contains(scope: Iterable[str], path: str) -> bool:
    path = _norm(path)
    for s in scope:
        s = _norm(s)
        if path == s.rstrip("/") or path.startswith(s.rstrip("/") + "/"):
            return True
    return False


def check_allowed(cmd: str) -> bool:
    cmd = cmd.strip()
    if SHELL_META.search(cmd):
        return False
    return any(r.match(cmd) for r in CHECK_ALLOW)


def load_pinned_paths(root: Path = ROOT) -> set[str]:
    """Các file bị pin bởi job thu nhãn (sửa vào sẽ khoá job): input_pins + runtime_pins."""
    pinned: set[str] = set()
    for plan in (root / "data/responses").glob("*/plan.json"):
        try:
            data = json.loads(plan.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for key in ("input_pins", "runtime_pins"):
            for item in data.get(key) or []:
                path = item.get("path") if isinstance(item, dict) else item
                if not isinstance(path, str):
                    continue
                p = Path(path)
                try:
                    pinned.add(str(p.resolve().relative_to(root.resolve())) if p.is_absolute() else path)
                except ValueError:
                    continue
    return pinned


def validate_task(t: Task, *, pinned: set[str] | None = None) -> list[str]:
    issues: list[str] = []
    if not TASK_ID_RE.match(t.id):
        issues.append(f"{t.id}: id không hợp lệ")
    if t.cls not in CLASSES:
        issues.append(f"{t.id}: class phải là A/B/C")
    if t.role not in wb.ROLE_MODE:
        issues.append(f"{t.id}: role lạ {t.role!r}")
    if t.model not in WORKER_MODELS:
        issues.append(f"{t.id}: model {t.model!r} không nằm trong danh sách worker")
    if t.access not in ("read", "write"):
        issues.append(f"{t.id}: access phải là read/write")
    if wb.ROLE_MODE.get(t.role) == "read_only" and (t.access != "read" or t.write_scope):
        issues.append(f"{t.id}: role chỉ đọc nhưng có quyền ghi")
    if t.access == "read" and t.write_scope:
        issues.append(f"{t.id}: access=read nhưng write_scope không rỗng")
    if t.access == "write" and not t.write_scope:
        issues.append(f"{t.id}: access=write cần write_scope cụ thể")
    if not t.objective.strip() or not t.acceptance:
        issues.append(f"{t.id}: thiếu objective hoặc acceptance")
    if len(t.context_vi) > CONTEXT_MAX_CHARS:
        issues.append(f"{t.id}: context_vi quá dài ({len(t.context_vi)} > {CONTEXT_MAX_CHARS})")
    for p in t.write_scope:
        n = _norm(p)
        if ".." in Path(n).parts or any(n.startswith(f) for f in FORBIDDEN_PREFIXES):
            issues.append(f"{t.id}: write_scope cấm {p!r}")
        if wb._is_tracking_path(n) or n.rstrip("/") in ("docs/templates", "docs"):
            issues.append(f"{t.id}: write_scope chạm file tracking của coordinator {p!r}")
    if t.cls == "A":
        bad = [c for c in t.checks if not check_allowed(c)]
        if bad:
            issues.append(f"{t.id}: lệnh kiểm ngoài allowlist phải là class B: {bad}")
        hit = sorted(p for p in (pinned or set()) if any(paths_overlap(p, s) for s in t.write_scope))
        if hit:
            issues.append(f"{t.id}: chạm file bị pin {hit[:3]} → phải là class B")
    return issues


def validate_queue(tasks: list[Task], *, pinned: set[str] | None = None,
                   known_ids: Iterable[str] = ()) -> list[str]:
    issues: list[str] = []
    ids = [t.id for t in tasks]
    seen: set[str] = set()
    for i in ids:
        if i in seen:
            issues.append(f"id trùng: {i}")
        seen.add(i)
    all_ids = seen | set(known_ids)
    for t in tasks:
        issues += validate_task(t, pinned=pinned)
        for d in t.deps:
            if d not in all_ids:
                issues.append(f"{t.id}: phụ thuộc không tồn tại {d}")
    # cycle detection (DFS)
    graph = {t.id: [d for d in t.deps if d in seen] for t in tasks}
    color: dict[str, int] = {}

    def dfs(n: str, stack: list[str]) -> None:
        color[n] = 1
        for m in graph.get(n, []):
            if color.get(m) == 1:
                issues.append("vòng phụ thuộc: " + " → ".join(stack + [n, m]))
            elif not color.get(m):
                dfs(m, stack + [n])
        color[n] = 2

    for n in graph:
        if not color.get(n):
            dfs(n, [])
    return issues


def load_queue(path: Path) -> list[Task]:
    return [Task.from_dict(r) for r in read_jsonl(path)]


# --------------------------------------------------------------------------- scheduling
def initial_status(t: Task, approved: set[str]) -> str:
    if t.cls == "C":
        return STATUS_NEVER
    if t.cls == "B" and t.id not in approved:
        return STATUS_WAITING
    return STATUS_PENDING


def ready_tasks(tasks: list[Task], status: dict[str, str], *, running_scopes: list[list[str]],
                slots: int) -> list[Task]:
    """Task sẵn sàng: pending, deps đã done, scope không chồng task đang chạy/đã chọn."""
    if slots <= 0:
        return []
    picked: list[Task] = []
    busy = [list(s) for s in running_scopes]
    for t in sorted(tasks, key=lambda x: (x.priority, x.id)):
        if status.get(t.id) != STATUS_PENDING:
            continue
        if any(status.get(d) != STATUS_DONE for d in t.deps):
            continue
        if any(paths_overlap(a, b) for scope in busy for a in t.write_scope for b in scope):
            continue
        picked.append(t)
        busy.append(list(t.write_scope))
        if len(picked) >= slots:
            break
    return picked


# --------------------------------------------------------------------------- quota
QUOTA_LINE = re.compile(r"^(?P<group>[^\t]+)\t(?P<kind>[^\t]+)\t(?P<pct>\d+(?:\.\d+)?)%\t(?P<reset>\S+)")


def parse_agy_usage(text: str) -> dict[str, dict[str, Any]]:
    """`agy usage` → {"gemini": {"weekly": (pct, reset), "five_hour": (pct, reset)}, ...}."""
    out: dict[str, dict[str, Any]] = {}
    for line in text.splitlines():
        m = QUOTA_LINE.match(line.strip("\n"))
        if not m:
            continue
        group = "gemini" if "gemini" in m["group"].lower() else "other"
        kind = "weekly" if "week" in m["kind"].lower() else ("five_hour" if "five" in m["kind"].lower() or "5" in m["kind"] else m["kind"].lower())
        out.setdefault(group, {})[kind] = {"pct": float(m["pct"]), "reset": m["reset"]}
    return out


@dataclass
class QuotaDecision:
    action: str  # "go" | "wait" | "stop" | "unknown"
    reason: str
    until: str | None = None


def quota_decision(usage: dict, *, floor_weekly: float, floor_5h: float) -> QuotaDecision:
    g = usage.get("gemini") or {}
    wk, fh = g.get("weekly"), g.get("five_hour")
    if not wk and not fh:
        return QuotaDecision("unknown", "không đọc được agy usage")
    if wk and wk["pct"] <= floor_weekly:
        return QuotaDecision("stop", f"quota tuần Gemini còn {wk['pct']:.0f}% ≤ sàn {floor_weekly:.0f}%", wk["reset"])
    if fh and fh["pct"] <= floor_5h:
        return QuotaDecision("wait", f"quota 5 giờ Gemini còn {fh['pct']:.0f}% ≤ sàn {floor_5h:.0f}%", fh["reset"])
    return QuotaDecision("go", "đủ quota")


# --------------------------------------------------------------------------- git snapshot (gate G2)
def git_dirty_snapshot(root: Path = ROOT) -> dict[str, str | None]:
    """{path: sha256 | None(deleted)} cho mọi file đang khác HEAD hoặc untracked (không ignored)."""
    out = subprocess.run(["git", "status", "--porcelain", "-z", "-uall"], cwd=root,
                         capture_output=True, check=True).stdout.decode("utf-8", "replace")
    snap: dict[str, str | None] = {}
    entries = out.split("\0")
    i = 0
    while i < len(entries):
        e = entries[i]
        i += 1
        if len(e) < 4:
            continue
        code, path = e[:2], e[3:]
        if code[0] in "RC":  # rename: next entry is the source path
            i += 1
        f = root / path
        snap[path] = hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None
    return snap


def changed_since(before: dict[str, str | None], after: dict[str, str | None]) -> list[str]:
    paths = set(before) | set(after)
    return sorted(p for p in paths if before.get(p, "∅") != after.get(p, "∅"))


def scope_violations(changed: list[str], own_scope: list[str], other_scopes: list[list[str]],
                     extra_ignore: Iterable[str] = ()) -> list[str]:
    ignore = tuple(IGNORE_CHANGE_PREFIXES) + tuple(extra_ignore)
    bad = []
    for p in changed:
        if p.startswith(ignore) or "/__pycache__/" in p:
            continue
        if scope_contains(own_scope, p) or any(scope_contains(s, p) for s in other_scopes):
            continue
        bad.append(p)
    return bad


def run_checks(cmds: list[str], *, root: Path = ROOT, timeout: int = 900) -> list[dict]:
    results = []
    for c in cmds:
        if not check_allowed(c):
            results.append({"cmd": c, "ok": False, "exit": None, "tail": "lệnh không nằm trong allowlist"})
            continue
        t0 = time.time()
        try:
            p = subprocess.run(shlex.split(c), cwd=root, capture_output=True, text=True, timeout=timeout)
            tail = (p.stdout + p.stderr).strip()[-800:]
            results.append({"cmd": c, "ok": p.returncode == 0, "exit": p.returncode, "tail": tail,
                            "seconds": round(time.time() - t0, 1)})
        except subprocess.TimeoutExpired:
            results.append({"cmd": c, "ok": False, "exit": None, "tail": f"timeout {timeout}s"})
    return results


# --------------------------------------------------------------------------- briefs
def worker_brief(t: Task, *, artifact_dir: str) -> str:
    objective = t.objective.strip()
    if t.context_vi.strip():
        objective += "\n\n### Ngữ cảnh scout đã trích (dùng thay cho đọc templates)\n" + t.context_vi.strip()
    forbidden = [
        "Không revert/reset/clean; không sửa file ngoài phạm vi ghi; không chạy git ghi (add/commit/push).",
        "Không gọi API model/live của bài toán NLP, không chạy thu nhãn, không `--confirm-test-once`.",
        "Không sửa `docs/templates/**`, `AGENTS.md`, file bị pin của job thu nhãn.",
    ]
    if t.checks:
        objective += "\n\n### Lệnh kiểm autopilot sẽ tự chạy sau khi bạn xong\n" + "\n".join(f"- `{c}`" for c in t.checks)
    return wb.build_brief(
        task_id=t.id, role=t.role, objective=objective,
        files=list(dict.fromkeys([*t.write_scope, *t.read_files])),
        acceptance=t.acceptance, week=t.week, artifact_dir=artifact_dir,
        forbidden=forbidden, compact=True,
    ) if t.access == "write" else wb.build_brief(
        task_id=t.id, role=t.role, objective=objective, files=t.read_files,
        acceptance=t.acceptance, week=t.week, artifact_dir=artifact_dir,
        forbidden=forbidden, compact=True,
    )


def feedback_prompt(t: Task, problems: list[str]) -> str:
    lines = [
        f"Cổng kiểm của autopilot chưa cho `{t.id}` qua. Sửa đúng các điểm dưới đây trong phạm vi ghi đã cấp,",
        "không làm lại phần đã đạt, rồi trả lại đúng một JSON kết quả theo schema như lần trước:",
        "",
        *[f"- {p}" for p in problems],
    ]
    return "\n".join(lines)


def review_brief(t: Task, *, review_id: str, changed: list[str], result: dict) -> str:
    files = "\n".join(f"- `{p}`" for p in changed) or "- (không có file thay đổi)"
    return "\n".join([
        f"# Review độc lập `{review_id}` cho task `{t.id}` (chỉ đọc)",
        "",
        "Bạn là reviewer. KHÔNG sửa file nào. Kiểm thay đổi của worker có đạt tiêu chí không,",
        "có lỗi đúng/sai, hồi quy, rò dữ liệu (leakage), hay test rỗng (assert không kiểm gì) không.",
        "",
        "## Mục tiêu của task",
        t.objective.strip(),
        "",
        "## Tiêu chí nghiệm thu",
        *[f"- {a}" for a in t.acceptance],
        "",
        "## File đã thay đổi (tự đọc bằng `git diff -- <file>`; file mới thì đọc trực tiếp)",
        files,
        "",
        "## Tóm tắt worker tự báo (không tin mặc định, phải kiểm)",
        (result.get("summary_vi") or "")[:700],
        "",
        "## Trả về",
        f"Đúng một JSON theo schema: task_id=`{review_id}`, role=`qa_reviewer`, files_changed=[].",
        "verdict=PASS nếu đạt; WARN nếu đạt nhưng có điểm nhỏ (ghi trong risks);",
        "BLOCKED nếu có lỗi phải sửa — ghi từng lỗi cụ thể (file:dòng + cách sửa) trong `proposal_vi`.",
        "Tối thiểu WARN (nêu rõ trong risks) nếu test được làm cho pass bằng cách nới/che phần đang kiểm",
        "(monkeypatch hàm hệ thống, lọc bớt dữ liệu, skip/xfail, bỏ assert) thay vì sửa nguyên nhân gốc.",
        "templates_delta: điền chuỗi ngắn, `state`=`review`.",
        "Không đọc toàn bộ docs/templates. Chỉ đọc file được liệt kê và code liên quan trực tiếp.",
    ])


def planner_brief(*, run_dir: str, existing: list[dict], want: int, initial: bool,
                  sources: list[str], focus: str = "") -> str:
    focus_lines = (["", "## ƯU TIÊN BẮT BUỘC (người dùng chỉ định)", focus,
                    "Ít nhất 2/3 số task phải thuộc ưu tiên này; ưu tiên task `access=write` có `write_scope` cụ thể",
                    "(code/test/notebook offline hoàn thiện mục checklist còn mở) hơn là review chỉ đọc.", ""]
                   if focus else [])
    existing_rows = "\n".join(
        f"- {e['id']} [{e['status']}] {e['title'][:80]}" for e in existing[-80:]
    ) or "- (chưa có)"
    src = "\n".join(f"- `{s}`" for s in sources)
    return "\n".join([
        f"# Scout + lập queue cho autopilot ({'lần đầu' if initial else 'nạp thêm'})",
        "",
        "Bạn là planner chỉ đọc (KHÔNG sửa file). Đọc plan hiện hành của repo rồi đổi thành task",
        f"nhỏ, độc lập, kiểm được. Trả tối đa {want} task mới theo schema `tasks`.",
        "",
        *focus_lines,
        "## Nguồn plan (đọc phần đầu/mục liên quan bằng `rg -n`/`sed -n`, không đọc cả file lớn)",
        src,
        "- `AGENTS.md` (quy ước), `docs/AGENT_TEAM.md` (role và phạm vi ghi)",
        "",
        "## Task đã có (không tạo trùng; có thể dùng id này trong deps)",
        existing_rows,
        "",
        "## Quy tắc tạo task",
        "- Mỗi task làm xong trong 10–40 tool call; một mục tiêu; `acceptance` đo được.",
        "- `class`: A = offline, tự chạy được (code, test, notebook, phân tích, docs ngoài templates);",
        "  B = cần người duyệt (sửa file bị pin của job thu nhãn, gọi API/live, đổi gold/split/threshold);",
        "  C = không tự động (test-once, commit/push/merge, xoá dữ liệu, đụng driver đang chạy).",
        "- `model`: `gemini-4-hydrogen-medium` mặc định; `-low` cho việc cơ học; `-high` khi cần suy luận;",
        "  `gemini-4-neon-medium` cho việc nặng (thiết kế/gỡ lỗi nhiều file).",
        "- `access=write` phải có `write_scope` là file/thư mục cụ thể; KHÔNG được chứa `docs/templates/`,",
        "  `AGENTS.md`, `.opencode/`, `.codex/`. Task chỉ đọc: `access=read`, `write_scope=[]`.",
        "- `checks`: chỉ dùng `.venv/bin/python -m pytest ...`, `.venv/bin/python -m py_compile ...`,",
        "  `.venv/bin/jupyter nbconvert --to notebook --execute ...`, `git diff --check`. Lệnh khác → class B.",
        "- `context_vi` (≤2000 ký tự): trích đúng dòng plan/templates liên quan kèm `path:dòng`, để worker",
        "  KHÔNG phải đọc templates. Đây là cách tiết kiệm token chính — viết kỹ.",
        "- `review=true` cho task sửa code/notebook; `false` cho task chỉ đọc/docs.",
        "- `priority` 1 (gấp) → 9; `deps` chỉ khi thật cần thứ tự; id dạng `AP001`, `AP002`… không trùng.",
        "",
        f"`task_id`=`PLAN`, status=`completed`, verdict=`PASS` nếu đã ra task; `summary_vi` nêu phạm vi đã đọc",
        "và các mục plan bị bỏ qua vì cần người quyết định.",
        f"(Thư mục run: `{run_dir}`.)",
    ])


def checkpoint_prompt(*, run_dir: str, inbox: str, start: int, end: int, report_path: str,
                      day_index: str) -> str:
    return "\n".join([
        "Bạn là Coordinator, đang chạy checkpoint tự động của autopilot (không có người đọc trực tiếp).",
        f"Đọc các dòng {start + 1}–{end} của `{inbox}` (mỗi dòng: task đã qua cổng hoặc bị chặn, kèm",
        "result gọn, gate, review). KHÔNG giao worker, KHÔNG sửa code.",
        "",
        "Việc phải làm:",
        "1. Với mỗi dòng: dùng `templates_delta` + gate để cập nhật ngay phần đầu",
        "   `docs/templates/progress.md` và `docs/templates/next-steps.md` (MỘT khối `AUTOPILOT` ≤ 20 dòng mỗi file:",
        "   sửa/thay khối đã có thay vì thêm khối mới; chi tiết dài để trong report),",
        "   có task_id, trạng thái, số liệu, bằng chứng). Đánh dấu checklist tuần chỉ khi delta chỉ rõ ô đó",
        "   và gate PASS.",
        f"2. Ghi tiếp (append) vào report đợt `{report_path}` một mục cho mỗi task; nếu file chưa có thì tạo",
        f"   theo mẫu report ngắn, và thêm link vào `{day_index}` nếu chưa có.",
        "   `docs/templates/README.md` và `docs/templates/next-steps.md` phải chứa link tới tên file report này",
        "   (test `tests/test_documentation_layout.py` kiểm điều đó).",
        "3. Không chép nội dung dài; trích ngắn kèm đường dẫn artifact.",
        "",
        "Cuối cùng trả đúng một JSON:",
        '{"status":"completed","verdict":"PASS","acked":["<task_id>",...],"summary_vi":"<=300 ký tự"}',
        "verdict=BLOCKED nếu không cập nhật được (nêu lý do trong summary_vi).",
    ])
