"""Detached supervisor for one worker (backend `agy` or `opencode`), with an explicit completion signal.

Backend `agy` (mặc định từ 18/12/2026, vì Codex không dùng được): chạy Antigravity CLI
headless `agy -p ... --output-format json --json-schema <result schema>`; resume qua
`--conversation <id>`; kết quả lấy từ `structured_output`. Backend `opencode` giữ nguyên
hành vi cũ (`opencode run --format json`).

Why this exists (sự cố 15/12/2026): the coordinator could not tell when a
detached `opencode run` finished because
  * the task path only appeared in the shell redirect `> .../run.json`, which is
    NOT part of the process argv, so `ps`-matching never saw a running worker;
  * retries wrote run1..run27.json but status/retry only read run.json..run3.json;
  * a provider error (503) and a real answer both just "end the process".

This supervisor owns the whole lifecycle of one task and writes a single,
atomically-replaced `state.json` that is the only source of truth:

    RUNNING -> (RETRY_WAIT -> RUNNING)* -> DONE | FAILED | PROVIDER_DOWN

Terminal states also write `result.json` (DONE only) and an empty `.done` file.

    # start (returns immediately; the supervisor is setsid-detached)
    .venv/bin/python scripts/worker_run.py launch --task T31 --agent data_engineer \
        --variant high --brief data/processed/audits/<ngày>/coord-tasks/T31/brief.md

    # then the coordinator blocks once instead of polling by hand
    .venv/bin/python scripts/worker_status.py --wait T31 T32 T33 --timeout 540
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OPENCODE = os.environ.get("OPENCODE_BIN") or str(Path.home() / ".opencode/bin/opencode")
DEFAULT_MODEL = "codex/gpt-6.3-astra"  # opencode backend only
AGY = os.environ.get("AGY_BIN") or shutil.which("agy") or str(Path.home() / ".local/bin/agy")
AGY_DEFAULT_MODEL = "gemini-4-hydrogen-medium"
DEFAULT_BACKEND = os.environ.get("WORKER_BACKEND", "agy")
# Lỗi tạm thời của provider (retry trong cùng conversation) và lỗi cạn quota (dừng ngay).
_TRANSIENT_RE = re.compile(r"\b(429|500|502|503|504)\b|rate.?limit|overload|unavailable|try again|timed? ?out|deadline", re.I)
_QUOTA_RE = re.compile(r"quota|resource.?exhausted|limit (?:reached|exceeded)|out of credits", re.I)
TERMINAL = {"DONE", "FAILED", "PROVIDER_DOWN"}
CONTINUE_PROMPT = (
    "Tiếp tục đúng nhiệm vụ trong brief ở tin nhắn đầu, không làm lại phần đã xong. "
    "Kết thúc bằng đúng một khối JSON kết quả theo schema trong brief "
    "(task_id, role, status, verdict, summary_vi, proposal_vi, files_changed, evidence, "
    "risks, next_step_vi, templates_delta)."
)


def default_tasks_dir() -> Path:
    env = os.environ.get("TASKS_DIR")
    if env:
        return (ROOT / env).resolve() if not os.path.isabs(env) else Path(env)
    today = dt.datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
    return ROOT / "data/processed/audits" / today / "coord-tasks"


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json_atomic(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# --------------------------------------------------------------------------- parsing
def _json_objects(text: str):
    """Yield every top-level JSON object embedded in free text (fences allowed)."""
    dec = json.JSONDecoder()
    i = text.find("{")
    while i != -1:
        try:
            obj, end = dec.raw_decode(text, i)
        except ValueError:
            i = text.find("{", i + 1)
            continue
        if isinstance(obj, dict):
            yield obj
        i = text.find("{", end)


def parse_attempt(path: Path) -> dict:
    """Classify one `opencode run --format json` event stream.

    Returns {session_id, verdict(dict|None), finished_stop(bool), error(dict|None),
             tokens(dict)}. Only assistant `text` parts are searched for the verdict,
    never tool output (a tool may have printed the brief's schema).
    """
    out = {"session_id": None, "verdict": None, "finished_stop": False,
           "error": None, "tokens": {"input": 0, "output": 0, "cache_read": 0}}
    if not path.is_file():
        return out
    for raw in path.read_text(errors="replace").splitlines():
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            ev = json.loads(raw)
        except ValueError:
            continue
        out["session_id"] = out["session_id"] or ev.get("sessionID")
        etype = ev.get("type")
        part = ev.get("part") or {}
        if etype == "error":
            out["error"] = ev.get("error") or {"message": "unknown error"}
        elif etype == "text" and part.get("text"):
            for obj in _json_objects(part["text"]):
                if "verdict" in obj and "status" in obj:
                    out["verdict"] = obj
        elif etype == "step_finish":
            tok = part.get("tokens") or {}
            out["tokens"]["input"] += tok.get("input") or 0
            out["tokens"]["output"] += tok.get("output") or 0
            out["tokens"]["cache_read"] += (tok.get("cache") or {}).get("read") or 0
            out["finished_stop"] = part.get("reason") == "stop"
            if out["finished_stop"]:
                out["error"] = None  # a later successful step supersedes earlier errors
    return out


def parse_agy_attempt(path: Path) -> dict:
    """Classify one `agy -p --output-format json` run (stdout+stderr merged).

    The envelope is one JSON object with `conversation_id`, `status`, `response`,
    `structured_output`, `usage`. Anything else (warnings, crash text) is kept only
    as error text. Same return shape as `parse_attempt`.
    """
    out = {"session_id": None, "verdict": None, "finished_stop": False,
           "error": None, "tokens": {"input": 0, "output": 0, "cache_read": 0}}
    if not path.is_file():
        out["error"] = {"message": "no output file"}
        return out
    text = path.read_text(errors="replace")
    env = None
    for obj in _json_objects(text):
        if "conversation_id" in obj or ("status" in obj and "usage" in obj):
            env = obj
    if env is None:
        tail = text.strip()[-400:] or "empty output"
        out["error"] = {"message": tail, "type": _classify(tail)}
        return out
    out["session_id"] = env.get("conversation_id")
    usage = env.get("usage") or {}
    out["tokens"]["input"] = int(usage.get("input_tokens") or 0)
    out["tokens"]["output"] = int(usage.get("output_tokens") or 0) + int(usage.get("thinking_tokens") or 0)
    out["tokens"]["cache_read"] = int(usage.get("cache_read_tokens") or 0)
    so = env.get("structured_output")
    if isinstance(so, dict) and "verdict" in so and "status" in so:
        out["verdict"] = so
    elif isinstance(env.get("response"), str):
        for obj in _json_objects(env["response"]):
            if "verdict" in obj and "status" in obj:
                out["verdict"] = obj
    status = str(env.get("status") or "")
    if status.upper() == "SUCCESS":
        out["finished_stop"] = True
    else:
        msg = json.dumps({k: env.get(k) for k in ("status", "error", "response") if env.get(k)},
                         ensure_ascii=False)[:400]
        out["error"] = {"message": msg, "type": _classify(msg)}
    return out


def _classify(msg: str) -> str:
    if _QUOTA_RE.search(msg):
        return "provider.quota"
    if _TRANSIENT_RE.search(msg):
        return "provider.transient"
    return "worker.error"


def is_quota_error(err: dict | None) -> bool:
    return bool(err) and str(err.get("type", "")) == "provider.quota"


def build_cmd(args: argparse.Namespace, session_id: str | None, prompt: str, model: str) -> list[str]:
    if args.backend == "opencode":
        cmd = [OPENCODE, "run", "--format", "json", "--agent", args.agent, "--model", model]
        if session_id:
            return cmd + ["--session", session_id, prompt]
        return cmd + ["--title", f"{args.task} {args.agent}", prompt]
    cmd = [AGY, "-p", prompt, "--output-format", "json", "--print-timeout", args.print_timeout,
           "--disable-slash-commands", "--model", model]
    if args.schema_file:
        cmd += ["--json-schema", str(args.schema_file)]
    if args.effort:
        cmd += ["--effort", args.effort]
    if session_id:
        cmd += ["--conversation", session_id]
    if args.access == "read":
        cmd += ["--sandbox"]
    else:
        cmd += list(args.agy_write_flags.split()) if args.agy_write_flags else []
    return cmd


def is_provider_error(err: dict | None) -> bool:
    if not err:
        return False
    status = err.get("status")
    etype = str(err.get("type", ""))
    return status in (429, 500, 502, 503, 504) or (etype.startswith("provider.") and etype != "provider.quota")


# --------------------------------------------------------------------------- supervise
def supervise(args: argparse.Namespace) -> int:
    tdir = Path(args.tasks_dir) / args.task
    tdir.mkdir(parents=True, exist_ok=True)
    state_path = tdir / "state.json"
    brief_text = Path(args.brief).read_text(encoding="utf-8")
    resume_text = (Path(args.prompt_file).read_text(encoding="utf-8")
                   if args.prompt_file else CONTINUE_PROMPT)
    if args.backend == "agy":
        model = args.model or AGY_DEFAULT_MODEL
        if not args.schema_file:
            args.schema_file = str(tdir / "result.schema.json")
            sys.path.insert(0, str(ROOT))
            from src.worker_brief import result_json_schema
            write_json_atomic(Path(args.schema_file), result_json_schema())
        os.environ.setdefault("AGY_CLI_DISABLE_AUTO_UPDATE", "true")
    else:
        model = (args.model or DEFAULT_MODEL) + (f"#{args.variant}" if args.variant else "")
    state = {
        "task": args.task, "agent": args.agent, "model": model, "state": "RUNNING",
        "backend": args.backend, "access": args.access,
        "supervisor_pid": os.getpid(), "child_pid": None, "session_id": args.session,
        "attempt": 0, "max_attempts": args.max_attempts, "started_at": now_iso(),
        "updated_at": now_iso(), "last_error": None, "next_retry_at": None,
        "attempt_files": [], "tokens": {"input": 0, "output": 0, "cache_read": 0},
        "verdict": None, "status": None,
    }
    (tdir / ".done").unlink(missing_ok=True)

    def save(**kw):
        state.update(kw, updated_at=now_iso())
        write_json_atomic(state_path, state)

    save()
    deadline = time.time() + args.max_hours * 3600
    backoff = args.backoff
    # a relaunch (--session) keeps earlier attempt files: number after them
    offset = len(list(tdir.glob("attempt[0-9][0-9].jsonl")))
    for attempt in range(1, args.max_attempts + 1):
        out_file = tdir / f"attempt{offset + attempt:02d}.jsonl"
        prompt = resume_text if state["session_id"] else brief_text
        cmd = build_cmd(args, state["session_id"], prompt, model)
        with out_file.open("w") as fh:
            child = subprocess.Popen(cmd, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL)
            save(state="RUNNING", attempt=attempt, child_pid=child.pid, next_retry_at=None,
                 attempt_files=state["attempt_files"] + [out_file.name])
            beat = time.time()
            while child.poll() is None:  # heartbeat so a dead supervisor is detectable
                time.sleep(2)
                if time.time() - beat >= 15:
                    save()
                    beat = time.time()
        res = parse_agy_attempt(out_file) if args.backend == "agy" else parse_attempt(out_file)
        resume_text = CONTINUE_PROMPT  # a feedback prompt is sent once, retries just continue
        for k in state["tokens"]:
            state["tokens"][k] += res["tokens"][k]
        save(child_pid=None, exit_code=child.returncode,
             session_id=state["session_id"] or res["session_id"])

        if res["verdict"]:
            write_json_atomic(tdir / "result.json", res["verdict"])
            save(state="DONE", verdict=res["verdict"].get("verdict"),
                 status=res["verdict"].get("status"), last_error=None)
            break
        err = res["error"]
        if res["finished_stop"] and not err:
            # model stopped without the JSON block: ask once more in the same session
            save(last_error={"message": "stopped without verdict JSON"})
            continue
        if is_quota_error(err):
            save(state="PROVIDER_DOWN", last_error=err)  # quota: autopilot pauses, no blind retry
            break
        if not state["session_id"] and not is_provider_error(err):
            save(state="FAILED", last_error=err or {"message": "no session created"})
            break
        if err and not is_provider_error(err):
            save(state="FAILED", last_error=err)
            break
        if attempt == args.max_attempts or time.time() + backoff > deadline:
            save(state="PROVIDER_DOWN", last_error=err)
            break
        save(state="RETRY_WAIT", last_error=err,
             next_retry_at=(dt.datetime.now(dt.timezone.utc)
                            + dt.timedelta(seconds=backoff)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        time.sleep(backoff)
        backoff = min(backoff * 2, args.backoff_max)
    else:
        save(state="FAILED", last_error=state["last_error"] or {"message": "attempts exhausted"})

    if state["state"] not in TERMINAL:  # e.g. loop ended via `continue` on last attempt
        save(state="FAILED")
    (tdir / ".done").write_text(state["state"] + "\n")
    return 0 if state["state"] == "DONE" else 1


# --------------------------------------------------------------------------- launch
def launch(args: argparse.Namespace) -> int:
    tdir = Path(args.tasks_dir) / args.task
    st = tdir / "state.json"
    if st.is_file():
        cur = json.loads(st.read_text())
        pid = cur.get("supervisor_pid")
        if cur.get("state") not in TERMINAL and pid and _alive(pid):
            print(json.dumps({"task": args.task, "error": "already running", "pid": pid}))
            return 2
    if not Path(args.brief).is_file():
        print(json.dumps({"task": args.task, "error": f"brief not found: {args.brief}"}))
        return 2
    tdir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, __file__, "supervise", "--task", args.task, "--agent", args.agent,
           "--model", args.model, "--brief", str(Path(args.brief).resolve()),
           "--backend", args.backend, "--access", args.access, "--print-timeout", args.print_timeout,
           "--agy-write-flags", args.agy_write_flags,
           "--tasks-dir", str(Path(args.tasks_dir).resolve()),
           "--max-attempts", str(args.max_attempts), "--max-hours", str(args.max_hours),
           "--backoff", str(args.backoff), "--backoff-max", str(args.backoff_max)]
    if args.variant:
        cmd += ["--variant", args.variant]
    if args.session:
        cmd += ["--session", args.session]
    if args.effort:
        cmd += ["--effort", args.effort]
    if args.schema_file:
        cmd += ["--schema-file", str(Path(args.schema_file).resolve())]
    if args.prompt_file:
        cmd += ["--prompt-file", str(Path(args.prompt_file).resolve())]
    (tdir / ".done").unlink(missing_ok=True)
    with (tdir / "supervisor.log").open("a") as log:
        proc = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True)
    print(json.dumps({"task": args.task, "launched": True, "supervisor_pid": proc.pid,
                      "state_file": str(st.relative_to(ROOT) if st.is_relative_to(ROOT) else st)}))
    return 0


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # a zombie still "exists"; treat it as dead
    try:
        return Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z"
    except OSError:
        return True


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("launch", "supervise"):
        s = sub.add_parser(name)
        s.add_argument("--task", required=True)
        s.add_argument("--agent", required=True, help="role in .opencode/agents/")
        s.add_argument("--brief", required=True)
        s.add_argument("--backend", choices=("agy", "opencode"), default=DEFAULT_BACKEND)
        s.add_argument("--model", default="", help=f"agy: {AGY_DEFAULT_MODEL}; opencode: {DEFAULT_MODEL}")
        s.add_argument("--variant", default="", help="opencode only: high | xhigh | max")
        s.add_argument("--effort", default="", help="agy only: none|low|medium|high|xhigh|max")
        s.add_argument("--access", choices=("read", "write"), default="write",
                       help="agy: read → --sandbox; write → --agy-write-flags")
        s.add_argument("--agy-write-flags", default="--mode accept-edits")
        s.add_argument("--print-timeout", default="45m", help="agy -p bound (default waits forever)")
        s.add_argument("--schema-file", default="", help="agy --json-schema (default: result contract)")
        s.add_argument("--prompt-file", default="", help="resume prompt (feedback) instead of continue")
        s.add_argument("--session", default=None, help="resume an existing session/conversation id")
        s.add_argument("--tasks-dir", default=str(default_tasks_dir()))
        s.add_argument("--max-attempts", type=int, default=12)
        s.add_argument("--max-hours", type=float, default=3.0)
        s.add_argument("--backoff", type=int, default=60, help="first retry wait, seconds")
        s.add_argument("--backoff-max", type=int, default=900)
    args = p.parse_args(argv)
    return launch(args) if args.cmd == "launch" else supervise(args)


if __name__ == "__main__":
    raise SystemExit(main())
