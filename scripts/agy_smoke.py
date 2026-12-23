"""Smoke test headless cho Antigravity CLI (`agy`) làm worker.

Chạy `agy -p` (print mode, không tương tác) với --sandbox, ép JSON theo schema,
kiểm exit code / format / thời gian / file có bị ghi ngoài ý muốn không.

Không dùng token của opencode: `agy` dùng phiên OAuth Google đã đăng nhập sẵn.

Ví dụ:
    .venv/bin/python scripts/agy_smoke.py --out /tmp/opencode/agy-smoke
    .venv/bin/python scripts/agy_smoke.py --mock          # test offline, không tốn quota
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_AGY = Path.home() / ".local" / "bin" / "agy"

SCHEMA = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "first_heading": {"type": "string"},
        "lines_read": {"type": "integer"},
    },
    "required": ["ok", "first_heading", "lines_read"],
    "additionalProperties": False,
}

PROMPT = (
    "Đây là smoke test CHỈ ĐỌC. Không sửa, tạo hay xoá bất kỳ file nào. "
    "Đọc 5 dòng đầu của docs/templates/progress.md, lấy dòng đầu tiên bắt đầu bằng '#' "
    "(giữ nguyên văn bản, không thêm số dòng) và đếm số dòng đã đọc. "
    "Trả về JSON đúng schema."
)


def find_agy(explicit: str | None) -> str:
    if explicit:
        return explicit
    found = shutil.which("agy")
    if found:
        return found
    if DEFAULT_AGY.exists():
        return str(DEFAULT_AGY)
    raise SystemExit("ERROR: không tìm thấy agy (PATH hoặc ~/.local/bin/agy)")


def build_cmd(
    agy: str,
    prompt: str = PROMPT,
    model: str | None = None,
    effort: str | None = None,
    print_timeout: str = "150s",
    mode: str = "plan",
    schema: dict | None = None,
) -> list[str]:
    cmd = [
        agy,
        "-p",
        prompt,
        "--output-format",
        "json",
        "--sandbox",
        "--mode",
        mode,
        "--print-timeout",
        print_timeout,
        "--json-schema",
        json.dumps(schema or SCHEMA, ensure_ascii=False),
        "--disable-slash-commands",
    ]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["--effort", effort]
    return cmd


def git_status(repo: Path) -> str:
    try:
        return subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=20,
        ).stdout
    except Exception as exc:  # pragma: no cover - best effort
        return f"<git status lỗi: {exc}>"


def extract_json(raw: str) -> dict:
    """agy --output-format json có thể bọc kết quả trong envelope; thử vài cách."""
    raw = raw.strip()
    if not raw:
        raise ValueError("stdout rỗng")
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        # thử dòng cuối cùng là JSON, hoặc khối ```json ... ```
        lines = [ln for ln in raw.splitlines() if ln.strip()]
        for candidate in reversed(lines):
            try:
                obj = json.loads(candidate)
                break
            except json.JSONDecodeError:
                continue
        else:
            start, end = raw.find("{"), raw.rfind("}")
            if start == -1 or end <= start:
                raise ValueError("không tìm thấy JSON trong stdout")
            obj = json.loads(raw[start : end + 1])
    if isinstance(obj, dict) and isinstance(obj.get("structured_output"), dict):
        return obj["structured_output"]
    if isinstance(obj, dict) and "result" in obj:
        inner = obj["result"]
        if isinstance(inner, str):
            inner = extract_json(inner)
        if isinstance(inner, dict):
            return inner
    if isinstance(obj, dict) and "ok" in obj:
        return obj
    raise ValueError(f"JSON không có trường mong đợi: {list(obj)[:10] if isinstance(obj, dict) else type(obj)}")


def validate(obj: dict) -> list[str]:
    errs: list[str] = []
    if not isinstance(obj.get("ok"), bool):
        errs.append("ok phải là boolean")
    heading = obj.get("first_heading")
    if not isinstance(heading, str) or not heading.startswith("#"):
        errs.append("first_heading phải là chuỗi bắt đầu bằng '#'")
    lines = obj.get("lines_read")
    if not isinstance(lines, int) or not (1 <= lines <= 5):
        errs.append("lines_read phải là số nguyên 1..5")
    extra = set(obj) - set(SCHEMA["properties"])
    if extra:
        errs.append(f"trường lạ: {sorted(extra)}")
    return errs


def run_live(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    agy = find_agy(args.agy)
    cmd = build_cmd(
        agy,
        model=args.model,
        effort=args.effort,
        print_timeout=args.print_timeout,
        mode=args.mode,
    )
    before = git_status(ROOT)
    t0 = time.time()
    try:
        proc = subprocess.run(
            cmd,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=args.hard_timeout,
            stdin=subprocess.DEVNULL,
        )
        rc, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        rc = -9
        stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode() if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        timed_out = True
    elapsed = round(time.time() - t0, 2)
    after = git_status(ROOT)

    (out_dir / "stdout.txt").write_text(stdout or "")
    (out_dir / "stderr.txt").write_text(stderr or "")

    parsed: dict | None = None
    errors: list[str] = []
    if timed_out:
        errors.append(f"quá hard-timeout {args.hard_timeout}s (đã kill)")
    if rc != 0:
        errors.append(f"exit code {rc}")
    try:
        parsed = extract_json(stdout or "")
        errors += validate(parsed)
    except Exception as exc:
        errors.append(f"parse JSON: {exc}")

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "agy": agy,
        "cmd_flags": [c for c in cmd if not c.startswith("{") and c != PROMPT],
        "model": args.model,
        "effort": args.effort,
        "mode": args.mode,
        "sandbox": True,
        "exit_code": rc,
        "timed_out": timed_out,
        "elapsed_s": elapsed,
        "stdout_bytes": len(stdout or ""),
        "stderr_bytes": len(stderr or ""),
        "parsed": parsed,
        "valid": not errors,
        "errors": errors,
        "git_status_before": before.strip().splitlines(),
        "git_status_after": after.strip().splitlines(),
        "git_status_changed": before != after,
    }
    (out_dir / "smoke_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["valid"] else 1


def run_mock() -> int:
    """Kiểm logic build/extract/validate không cần gọi agy, không tốn quota."""
    cmd = build_cmd("agy")
    assert cmd[0] == "agy" and "-p" in cmd and "--sandbox" in cmd and "--json-schema" in cmd
    assert "--mode" in cmd and cmd[cmd.index("--mode") + 1] == "plan"
    # envelope kiểu agy
    env = json.dumps({"result": json.dumps({"ok": True, "first_heading": "# Progress", "lines_read": 5})})
    obj = extract_json(env)
    assert validate(obj) == [], validate(obj)
    # plain JSON
    obj2 = extract_json('```json\n{"ok": true, "first_heading": "# X", "lines_read": 3}\n```')
    assert validate(obj2) == []
    # sai schema phải bị bắt
    assert validate({"ok": "yes", "first_heading": "no", "lines_read": 0})
    assert validate({"ok": True, "first_heading": "# A", "lines_read": 2, "extra": 1})
    # command với model/effort
    c2 = build_cmd("agy", model="gemini-4-neon-high", effort="high")
    assert "gemini-4-neon-high" in c2 and c2[c2.index("--effort") + 1] == "high"
    print("MOCK PASS: build_cmd / extract_json / validate")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default="/tmp/opencode/agy-smoke", help="thư mục ghi stdout/stderr/report")
    p.add_argument("--agy", default=None, help="đường dẫn agy (mặc định dò PATH hoặc ~/.local/bin/agy)")
    p.add_argument("--model", default=os.environ.get("AGY_SMOKE_MODEL") or None)
    p.add_argument("--effort", default=None, choices=["none", "low", "medium", "high", "xhigh", "max"])
    p.add_argument("--mode", default="plan", choices=["plan", "auto", "accept-edits"])
    p.add_argument("--print-timeout", default="150s")
    p.add_argument("--hard-timeout", type=int, default=200, help="giây; kill nếu treo")
    p.add_argument("--mock", action="store_true", help="chỉ test offline, không gọi agy")
    args = p.parse_args(argv)
    if args.mock:
        return run_mock()
    return run_live(args)


if __name__ == "__main__":
    sys.exit(main())
