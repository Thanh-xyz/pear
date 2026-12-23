"""Is the worker done, and what did it say? Single objective answer for the coordinator.

New tasks (launched by `scripts/worker_run.py`) are read from `state.json`, whose
supervisor pid + heartbeat are checked, so a crashed supervisor shows as STALE
instead of RUNNING forever. Legacy tasks (plain `opencode run > run*.json`) are
classified from ALL `run*.json` files, newest first.

    .venv/bin/python scripts/worker_status.py T31 T32 T33
    .venv/bin/python scripts/worker_status.py --all
    # block until every task is terminal (one tool call instead of polling):
    .venv/bin/python scripts/worker_status.py --wait T31 T32 T33 --timeout 540

`--wait` exit codes: 0 all DONE, 1 all terminal but some FAILED/PROVIDER_DOWN/STALE,
3 timeout reached with tasks still running (just call --wait again).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from worker_run import TERMINAL, _alive, default_tasks_dir, parse_attempt  # noqa: E402

HEARTBEAT_STALE_S = 120
FINAL = TERMINAL | {"STALE", "NO RESULT"}


def _age_s(iso: str | None) -> float:
    if not iso:
        return 1e9
    t = dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    return (dt.datetime.now(dt.timezone.utc) - t).total_seconds()


def _legacy(tdir: Path) -> dict:
    files = sorted(tdir.glob("run*.json"),
                   key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
    if not files:
        return {"state": "NO RESULT", "attempts": 0}
    verdict, err, session = None, None, None
    for f in files:
        res = parse_attempt(f)
        session = session or res["session_id"]
        if res["verdict"]:
            verdict = res["verdict"]
        err = res["error"]  # error of the newest attempt matters
    # legacy runs cannot be liveness-checked reliably; a growing file is the hint
    newest = files[-1]
    recent = time.time() - newest.stat().st_mtime < HEARTBEAT_STALE_S
    if verdict:
        state = "DONE"
    elif recent:
        state = "RUNNING?"
    else:
        state = "FAILED" if err else "NO RESULT"
    return {"state": state, "attempts": len(files), "session_id": session,
            "verdict_obj": verdict, "last_error": err, "source": "legacy"}


def report(tasks_dir: Path, task: str) -> dict:
    tdir = tasks_dir / task
    st = tdir / "state.json"
    if st.is_file():
        s = json.loads(st.read_text())
        state = s.get("state")
        if state not in TERMINAL:
            pid = s.get("supervisor_pid")
            if not (pid and _alive(pid)) or _age_s(s.get("updated_at")) > HEARTBEAT_STALE_S:
                state = "STALE"  # supervisor died: relaunch with --session <id>
        result = {}
        if (tdir / "result.json").is_file():
            result = json.loads((tdir / "result.json").read_text())
        row = {"state": state, "attempts": s.get("attempt"), "session_id": s.get("session_id"),
               "verdict_obj": result or None, "last_error": s.get("last_error"),
               "next_retry_at": s.get("next_retry_at"), "tokens": s.get("tokens"),
               "source": "state.json"}
    elif (tdir / "supervisor.log").is_file() and not any(tdir.glob("run*.json")) \
            and time.time() - (tdir / "supervisor.log").stat().st_mtime < HEARTBEAT_STALE_S:
        # launch returned before the supervisor wrote state.json: not final yet
        row = {"state": "STARTING", "attempts": 0, "session_id": None, "source": "supervisor.log"}
    else:
        row = _legacy(tdir)
    v = row.pop("verdict_obj", None) or {}
    err = row.get("last_error") or {}
    row.update(task=task, verdict=v.get("verdict"), status=v.get("status"),
               summary_vi=(v.get("summary_vi") or "")[:300],
               files_changed=v.get("files_changed"),
               last_error=(f"{err.get('status', '')} {err.get('message', '')}".strip() or None))
    return row


def _print(rows: list[dict], as_json: bool) -> None:
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    for r in rows:
        tail = r["summary_vi"][:100] or (r.get("last_error") or "")
        print(f"{r['task']:<5} {r['state']:<13} {str(r['verdict'] or '-'):<8} "
              f"att={r.get('attempts') or 0:<3} {tail}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tasks", nargs="*", help="task ids, e.g. T28")
    p.add_argument("--all", action="store_true", help="every task dir")
    p.add_argument("--json", action="store_true")
    p.add_argument("--tasks-dir", default=str(default_tasks_dir()))
    p.add_argument("--wait", action="store_true", help="block until all tasks are terminal")
    p.add_argument("--timeout", type=int, default=540,
                   help="max seconds to block; keep below the shell tool timeout")
    p.add_argument("--interval", type=int, default=20)
    args = p.parse_args(argv)

    tasks_dir = Path(args.tasks_dir)
    tasks = args.tasks
    if args.all or not tasks:
        tasks = sorted((d.name for d in tasks_dir.iterdir() if d.is_dir()),
                       key=lambda n: int(re.sub(r"\D", "", n) or 0))

    if not args.wait:
        _print([report(tasks_dir, t) for t in tasks], args.json)
        return 0

    deadline = time.time() + args.timeout
    while True:
        rows = [report(tasks_dir, t) for t in tasks]
        if all(r["state"] in FINAL for r in rows):
            _print(rows, args.json)
            return 0 if all(r["state"] == "DONE" for r in rows) else 1
        if time.time() >= deadline:
            _print(rows, args.json)
            print("WAIT_TIMEOUT: còn task chưa xong, gọi lại --wait", file=sys.stderr)
            return 3
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
