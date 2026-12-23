"""Autopilot: DeepSeek điều phối, worker `agy` làm liên tục đến khi hết quota/queue.

Lệnh (thiết kế: docs/templates/plans/autopilot.md):

    # Mặc định (nhóm A tự duyệt): start trên run trống → planner tự lập queue, task A tự chạy
    .venv/bin/python scripts/autopilot.py start  --run-dir data/processed/autopilot/<run>

    # Tuỳ chọn: xem queue trước khi chạy
    .venv/bin/python scripts/autopilot.py plan   --run-dir data/processed/autopilot/<run>
    .venv/bin/python scripts/autopilot.py accept --run-dir data/processed/autopilot/<run>

    # 2. Chạy nền (setsid), rồi xem trạng thái bất cứ lúc nào
    .venv/bin/python scripts/autopilot.py start  --run-dir data/processed/autopilot/<run>
    .venv/bin/python scripts/autopilot.py status --run-dir data/processed/autopilot/<run>

    # 3. Duyệt task nhóm B / dừng
    .venv/bin/python scripts/autopilot.py approve --run-dir ... AP007 [--reject]
    touch data/processed/autopilot/<run>/STOP

`run --dry-run` in quyết định sẽ giao mà không chạy gì.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from src import autopilot as ap  # noqa: E402
from src import worker_brief as wb  # noqa: E402
from worker_run import OPENCODE, _alive, parse_attempt  # noqa: E402
from worker_status import report as task_report  # noqa: E402

PY = str(ROOT / ".venv/bin/python")
WORKER_RUN = str(ROOT / "scripts/worker_run.py")
COORD_AGENT = "hms-coordinator"
COORD_MODEL = "hms/deepseek-v4.1-flash-free"
PLAN_SOURCES = ["docs/templates/next-steps.md", "docs/templates/progress.md",
                "docs/templates/weeks/", "docs/templates/plans/", "plans/"]
TERMINAL_WORKER = {"DONE", "FAILED", "PROVIDER_DOWN", "STALE", "NO RESULT"}


def rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


class Autopilot:
    def __init__(self, run_dir: Path, args: argparse.Namespace):
        self.dir = run_dir.resolve()
        self.args = args
        self.tasks_dir = self.dir / "tasks"
        # a dry run must not leave fake "running" tasks in the real state file
        self.state_path = self.dir / ("state.dryrun.json" if getattr(args, "dry_run", False) else "state.json")
        self.queue_path = self.dir / "queue.jsonl"
        self.inbox_path = self.dir / "inbox.jsonl"
        self.events_path = self.dir / "events.jsonl"
        self.approvals_path = self.dir / "approvals.jsonl"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state = self._load_state()
        self.pinned = ap.load_pinned_paths()
        self.tasks: dict[str, ap.Task] = {t.id: t for t in ap.load_queue(self.queue_path)}
        self._sync_new_tasks()

    # ------------------------------------------------------------------ persistence
    def _load_state(self) -> dict:
        if self.state_path.is_file():
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        return {"created_at": ap.now_iso(), "tasks": {}, "acked": 0, "planner": {"rounds": 0,
                "exhausted": False, "running": None}, "checkpoint": {"running": None, "n": 0,
                "fails": 0}, "quota": {}, "consecutive_failures": 0, "report": None,
                "stopped": None}

    def save(self) -> None:
        self.state["updated_at"] = ap.now_iso()
        ap.write_json_atomic(self.state_path, self.state)

    def event(self, kind: str, **kw) -> None:
        row = {"ts": ap.now_iso(), "event": kind, **kw}
        ap.append_jsonl(self.events_path, row)
        print(json.dumps(row, ensure_ascii=False), flush=True)

    def rec(self, tid: str) -> dict:
        return self.state["tasks"].setdefault(tid, {})

    def _approved(self) -> tuple[set[str], set[str]]:
        ok, no = set(), set()
        for r in ap.read_jsonl(self.approvals_path):
            (ok if r.get("approve") else no).add(r.get("id"))
        return ok, no - ok

    def _sync_new_tasks(self) -> None:
        ok, no = self._approved()
        for t in self.tasks.values():
            r = self.rec(t.id)
            if "status" not in r:
                r.update(status=ap.initial_status(t, ok), attempts=0, feedback_rounds=0,
                         review_rounds=0, phase="work", session_id=None, tokens={})
            if r["status"] == ap.STATUS_WAITING and t.id in ok:
                r["status"] = ap.STATUS_PENDING
                self.event("approved", task=t.id)
            elif r["status"] == ap.STATUS_WAITING and t.id in no:
                r["status"] = ap.STATUS_NEVER
                self.event("rejected", task=t.id)

    # ------------------------------------------------------------------ helpers
    def status_of(self) -> dict[str, str]:
        return {tid: r.get("status") for tid, r in self.state["tasks"].items()}

    def running_ids(self) -> list[str]:
        return [tid for tid, r in self.state["tasks"].items()
                if r.get("status") in (ap.STATUS_RUNNING, ap.STATUS_REVIEW)]

    def busy_slots(self) -> int:
        n = len(self.running_ids())
        n += 1 if self.state["planner"].get("running") else 0
        return n

    def launch(self, *, task_id: str, agent: str, brief: str, model: str, access: str,
               session: str | None = None, prompt: str | None = None,
               schema: dict | None = None, effort: str = "") -> bool:
        tdir = self.tasks_dir / task_id
        tdir.mkdir(parents=True, exist_ok=True)
        bpath = tdir / "brief.md"
        if not session:
            bpath.write_text(brief, encoding="utf-8")
        backend = getattr(self.args, "backend", "agy")
        if backend == "opencode":  # xingchiapi qua OpenCode: ép model sol, effort -> variant
            model = self.oc_model_for(task_id)
            if schema is not None and not session:  # opencode không có --json-schema: nhúng vào brief
                bpath.write_text(brief + "\n\n## Định dạng kết quả bắt buộc\nKết thúc bằng MỘT JSON object "
                                 "đúng schema sau (không bọc thêm gì):\n```json\n"
                                 + json.dumps(schema, ensure_ascii=False) + "\n```\n", encoding="utf-8")
        cmd = [PY, WORKER_RUN, "launch", "--task", task_id, "--agent", agent, "--brief", str(bpath),
               "--tasks-dir", str(self.tasks_dir), "--backend", backend, "--model", model,
               "--access", access, "--print-timeout", self.args.print_timeout,
               "--max-attempts", "6", "--max-hours", "3"]
        if backend == "opencode":
            if effort in ("high", "xhigh", "max"):
                cmd += ["--variant", effort]
        elif effort:
            cmd += ["--effort", effort]
        if session:
            cmd += ["--session", session]
        if prompt:
            pf = tdir / f"feedback-{int(time.time())}.md"
            pf.write_text(prompt, encoding="utf-8")
            cmd += ["--prompt-file", str(pf)]
        if schema is not None:
            sf = tdir / "schema.json"
            ap.write_json_atomic(sf, schema)
            cmd += ["--schema-file", str(sf)]
        if self.args.dry_run:
            self.event("dry_launch", task=task_id, model=model, access=access)
            return True
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        ok = p.returncode == 0
        self.event("launch" if ok else "launch_error", task=task_id, model=model, access=access,
                   resume=bool(session), out=(p.stdout + p.stderr).strip()[-300:])
        return ok

    def oc_model_for(self, task_id: str) -> str:
        """Mỗi worker một key xingchiapi: chọn provider worker1/2/3 đang rảnh nhất; giữ nguyên cho cùng task."""
        provs = [p for p in self.args.oc_providers.split(",") if p]
        if not provs:
            return self.args.oc_model
        slots = self.state.setdefault("oc_slots", {})
        if task_id in slots:
            return f"{slots[task_id]}/{self.args.oc_model.split('/', 1)[-1]}"
        base = task_id.split("-R")[0]
        active = {slots[t] for t in slots if t != task_id and (not (self.tasks_dir / t / ".done").exists())}
        free = [p for p in provs if p not in active] or provs
        slots[task_id] = free[0]
        return f"{free[0]}/{self.args.oc_model.split('/', 1)[-1]}"

    def worker_row(self, task_id: str) -> dict:
        return task_report(self.tasks_dir, task_id)

    def worker_result(self, task_id: str) -> dict:
        f = self.tasks_dir / task_id / "result.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}

    def worker_state(self, task_id: str) -> dict:
        f = self.tasks_dir / task_id / "state.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}

    # ------------------------------------------------------------------ quota
    def refresh_quota(self, force: bool = False) -> ap.QuotaDecision:
        if getattr(self.args, "backend", "agy") == "opencode":  # quota agy không áp dụng
            return ap.QuotaDecision("go", "backend opencode: không kiểm quota agy")
        q = self.state["quota"]
        if not force and q.get("checked_at") and time.time() - q.get("checked_ts", 0) < self.args.quota_every:
            return ap.QuotaDecision(q["action"], q["reason"], q.get("until"))
        agy = shutil.which("agy") or str(Path.home() / ".local/bin/agy")
        try:
            out = subprocess.run([agy, "usage"], capture_output=True, text=True, timeout=60).stdout
        except (OSError, subprocess.TimeoutExpired) as exc:
            out = f"error {exc}"
        usage = ap.parse_agy_usage(out)
        d = ap.quota_decision(usage, floor_weekly=self.args.floor_weekly, floor_5h=self.args.floor_5h)
        if q.get("action") != d.action:
            self.event("quota", action=d.action, reason=d.reason, until=d.until,
                       gemini=usage.get("gemini"))
        self.state["quota"] = {"action": d.action, "reason": d.reason, "until": d.until,
                               "checked_at": ap.now_iso(), "checked_ts": time.time(),
                               "usage": usage}
        return d

    # ------------------------------------------------------------------ writer phase
    def start_task(self, t: ap.Task) -> None:
        r = self.rec(t.id)
        art = rel(self.dir / "artifacts" / t.id)
        snap = ap.git_dirty_snapshot()
        ap.write_json_atomic(self.dir / "snapshots" / f"{t.id}.json", snap)
        running = self.running_ids()
        if self.launch(task_id=t.id, agent=t.role, brief=ap.worker_brief(t, artifact_dir=art),
                       model=t.model, access=t.access, effort=t.effort):
            r.update(status=ap.STATUS_RUNNING, phase="work", attempts=r.get("attempts", 0) + 1,
                     started_at=r.get("started_at") or ap.now_iso(),
                     overlap=sorted(set(r.get("overlap", [])) | set(running)),
                     checkpoint_during=bool(self.state["checkpoint"].get("running")))
            for o in running:  # the others now overlap with this one too
                ro = self.rec(o)
                ro["overlap"] = sorted(set(ro.get("overlap", [])) | {t.id})

    def resume_task(self, t: ap.Task, *, prompt: str | None, phase: str = "work") -> None:
        r = self.rec(t.id)
        wid = t.id if phase == "work" else r.get("review_id")
        st = self.worker_state(wid)
        model = t.model if phase == "work" else self.args.reviewer_model
        access = t.access if phase == "work" else "read"
        if self.launch(task_id=wid, agent=t.role if phase == "work" else "qa_reviewer", brief="",
                       model=model, access=access, session=st.get("session_id"), prompt=prompt,
                       effort=t.effort if phase == "work" else ""):
            r.update(status=ap.STATUS_RUNNING if phase == "work" else ap.STATUS_REVIEW,
                     phase=phase, attempts=r.get("attempts", 0) + 1)

    def finish(self, t: ap.Task, status: str, *, reason: str, result: dict | None = None,
               gate: dict | None = None, review: dict | None = None) -> None:
        r = self.rec(t.id)
        r.update(status=status, finished_at=ap.now_iso(), reason=reason)
        tokens = {}
        for wid in (t.id, r.get("review_id")):
            if wid:
                for k, v in (self.worker_state(wid).get("tokens") or {}).items():
                    tokens[k] = tokens.get(k, 0) + int(v or 0)
        r["tokens"] = tokens
        compact = {k: (result or {}).get(k) for k in ("status", "verdict", "summary_vi", "files_changed",
                                                     "risks", "next_step_vi", "templates_delta")}
        compact["evidence"] = ((result or {}).get("evidence") or [])[:6]
        ap.append_jsonl(self.inbox_path, {
            "ts": ap.now_iso(), "id": t.id, "title": t.title, "week": t.week, "role": t.role,
            "model": t.model, "status": status, "reason": reason, "result": compact, "gate": gate,
            "review": review, "tokens": tokens, "attempts": r.get("attempts"),
            "feedback_rounds": r.get("feedback_rounds"),
            "artifacts": rel(self.dir / "artifacts" / t.id),
        })
        if status == ap.STATUS_DONE:
            self.state["consecutive_failures"] = 0
        elif status in (ap.STATUS_FAILED, ap.STATUS_BLOCKED):
            self.state["consecutive_failures"] = self.state.get("consecutive_failures", 0) + 1
        self.event("finish", task=t.id, status=status, reason=reason, tokens=tokens)

    def gate(self, t: ap.Task, result: dict) -> tuple[list[str], dict]:
        problems: list[str] = []
        issues = wb.validate_result(result)
        problems += [f"hợp đồng JSON: {i}" for i in issues]
        before = json.loads((self.dir / "snapshots" / f"{t.id}.json").read_text(encoding="utf-8"))
        after = ap.git_dirty_snapshot()
        changed = ap.changed_since(before, after)
        r = self.rec(t.id)
        ids = (set(self.running_ids()) | set(r.get("overlap", []))) - {t.id}
        others = [self.tasks[o].write_scope for o in ids if o in self.tasks]
        own = t.write_scope if t.access == "write" else []
        # coordinator tick checklist tuần ngay khi task xong; worker bị cấm ghi vùng này
        extra = (("docs/templates/", "docs/20") if r.get("checkpoint_during")
                 else ("docs/templates/weeks/", "docs/templates/progress.md", "docs/templates/next-steps.md"))
        bad = ap.scope_violations(changed, own, others, extra_ignore=extra)
        mine = [p for p in changed if ap.scope_contains(own, p)]
        checks = list(t.checks)
        tracked = [p for p in mine if (ROOT / p).is_file()]
        if tracked:
            checks.append("git diff --check " + " ".join(tracked))
        results = ap.run_checks(checks) if checks else []
        for c in results:
            if not c["ok"]:
                problems.append(f"lệnh kiểm FAIL `{c['cmd']}` (exit {c['exit']}): {c['tail'][-400:]}")
        if bad:  # never ask a worker to revert: the change may be the user's own edit
            problems.insert(0, "SCOPE: file ngoài phạm vi bị đổi trong lúc task chạy: " + ", ".join(bad[:10]))
        gate = {"contract_issues": issues, "changed": mine, "scope_violations": bad,
                "checks": [{k: c.get(k) for k in ("cmd", "ok", "exit", "seconds")} for c in results],
                "ok": not problems}
        ap.write_json_atomic(self.dir / "gates" / f"{t.id}.json", {**gate, "problems": problems})
        return problems, gate

    def on_work_done(self, t: ap.Task) -> None:
        r = self.rec(t.id)
        result = self.worker_result(t.id)
        if str(result.get("status")) in ("blocked", "failed", "cancelled") or result.get("verdict") == "BLOCKED":
            self.finish(t, ap.STATUS_BLOCKED, reason="worker tự báo BLOCKED: " + str(result.get("summary_vi", ""))[:200],
                        result=result)
            return
        problems, gate = self.gate(t, result)
        r["last_gate"] = gate
        if gate["scope_violations"]:
            self.finish(t, ap.STATUS_BLOCKED, reason="cần người kiểm: " + problems[0][:250],
                        result=result, gate=gate)
            return
        if problems:
            self.feedback_or_block(t, problems, result=result, gate=gate, source="gate")
            return
        if t.review and gate["changed"]:
            self.start_review(t, result, gate["changed"])
            return
        self.finish(t, ap.STATUS_DONE, reason="gate PASS" + ("" if t.review else " (không cần review)"),
                    result=result, gate=gate)

    def feedback_or_block(self, t: ap.Task, problems: list[str], *, result: dict, gate: dict | None,
                          source: str, review: dict | None = None) -> None:
        r = self.rec(t.id)
        if r.get("feedback_rounds", 0) >= self.args.max_feedback:
            self.finish(t, ap.STATUS_BLOCKED, reason=f"{source}: hết {self.args.max_feedback} vòng sửa; "
                        + "; ".join(problems)[:300], result=result, gate=gate, review=review)
            return
        r["feedback_rounds"] = r.get("feedback_rounds", 0) + 1
        self.event("feedback", task=t.id, source=source, round=r["feedback_rounds"], problems=problems[:5])
        self.resume_task(t, prompt=ap.feedback_prompt(t, problems), phase="work")

    # ------------------------------------------------------------------ review phase
    def start_review(self, t: ap.Task, result: dict, changed: list[str]) -> None:
        r = self.rec(t.id)
        r["review_rounds"] = r.get("review_rounds", 0) + 1
        rid = f"{t.id}-R{r['review_rounds']}"
        r["review_id"] = rid
        if self.launch(task_id=rid, agent="qa_reviewer", model=self.args.reviewer_model, access="read",
                       brief=ap.review_brief(t, review_id=rid, changed=changed, result=result)):
            r.update(status=ap.STATUS_REVIEW, phase="review")

    def on_review_done(self, t: ap.Task) -> None:
        r = self.rec(t.id)
        rv = self.worker_result(r["review_id"])
        review = {k: rv.get(k) for k in ("verdict", "summary_vi", "proposal_vi", "risks")}
        result = self.worker_result(t.id)
        if rv.get("verdict") in ("PASS", "WARN"):
            self.finish(t, ap.STATUS_DONE, reason=f"gate PASS + review {rv.get('verdict')}", result=result,
                        gate=r.get("last_gate"), review=review)
            return
        problems = [f"reviewer: {rv.get('proposal_vi') or rv.get('summary_vi') or 'BLOCKED không lý do'}"]
        problems += [f"reviewer risk: {x}" for x in (rv.get("risks") or [])[:3]]
        self.feedback_or_block(t, problems, result=result, gate=r.get("last_gate"), source="review",
                               review=review)

    # ------------------------------------------------------------------ poll workers
    def poll(self) -> None:
        for tid in self.running_ids():
            t = self.tasks[tid]
            r = self.rec(tid)
            wid = tid if r.get("phase") == "work" else r.get("review_id")
            row = self.worker_row(wid)
            state = row.get("state")
            if state not in TERMINAL_WORKER:
                continue
            if state == "DONE":
                self.on_work_done(t) if r.get("phase") == "work" else self.on_review_done(t)
                continue
            err = self.worker_state(wid).get("last_error") or {}
            if state == "PROVIDER_DOWN":
                r["status"] = ap.STATUS_PAUSED
                self.event("paused", task=tid, phase=r.get("phase"), error=str(err)[:200])
                self.refresh_quota(force=True)
                continue
            if state == "STALE" and r.get("attempts", 0) < 4:
                self.event("stale_resume", task=tid)
                self.resume_task(t, prompt=None, phase=r.get("phase", "work"))
                continue
            self.finish(t, ap.STATUS_FAILED, reason=f"worker {state}: {str(err)[:200]}",
                        result=self.worker_result(tid))

    def resume_paused(self, slots: int) -> int:
        n = 0
        for tid, r in self.state["tasks"].items():
            if n >= slots:
                break
            if r.get("status") == ap.STATUS_PAUSED and tid in self.tasks:
                self.event("resume_paused", task=tid)
                self.resume_task(self.tasks[tid], prompt=None, phase=r.get("phase", "work"))
                n += 1
        return n

    # ------------------------------------------------------------------ planner
    def start_planner(self, *, initial: bool) -> None:
        pl = self.state["planner"]
        pl["rounds"] = pl.get("rounds", 0) + 1
        pid = f"PLAN-{pl['rounds']:02d}"
        existing = [{"id": t.id, "title": t.title, "status": self.rec(t.id).get("status")}
                    for t in self.tasks.values()]
        brief = ap.planner_brief(run_dir=rel(self.dir), existing=existing, want=self.args.refill_size,
                                 initial=initial, sources=PLAN_SOURCES,
                                 focus=getattr(self.args, "focus", ""))
        if self.launch(task_id=pid, agent="research_reader", brief=brief, model=self.args.planner_model,
                       access="read", schema=ap.planner_result_schema()):
            pl["running"] = pid

    def poll_planner(self, *, auto_accept: bool) -> list[ap.Task] | None:
        pl = self.state["planner"]
        pid = pl.get("running")
        if not pid:
            return None
        row = self.worker_row(pid)
        if row.get("state") not in TERMINAL_WORKER:
            return None
        pl["running"] = None
        if row.get("state") != "DONE":
            self.event("planner_failed", planner=pid, state=row.get("state"))
            if row.get("state") == "PROVIDER_DOWN":
                self.refresh_quota(force=True)
            return []
        res = self.worker_result(pid)
        new, rejected = [], []
        for d in res.get("tasks") or []:
            try:
                t = ap.Task.from_dict(d)
            except TypeError as exc:
                rejected.append({"task": d.get("id"), "issues": [str(exc)]})
                continue
            if t.id in self.tasks:
                rejected.append({"task": t.id, "issues": ["id đã tồn tại"]})
                continue
            issues = ap.validate_task(t, pinned=self.pinned) + [
                i for i in ap.validate_queue([t], known_ids=self.tasks) if "phụ thuộc" in i]
            if issues:
                rejected.append({"task": t.id, "issues": issues})
                continue
            new.append(t)
        self.event("planner_done", planner=pid, new=len(new), rejected=len(rejected),
                   summary=str(res.get("summary_vi", ""))[:300])
        if rejected:
            ap.append_jsonl(self.dir / "planner-rejected.jsonl", {"planner": pid, "rejected": rejected})
        if not new:
            pl["exhausted"] = True
        if auto_accept:
            for t in new:
                ap.append_jsonl(self.queue_path, t.to_dict())
                self.tasks[t.id] = t
            self._sync_new_tasks()
        return new

    # ------------------------------------------------------------------ checkpoint (DeepSeek)
    def maybe_checkpoint(self, *, force: bool = False) -> None:
        cp = self.state["checkpoint"]
        total = len(ap.read_jsonl(self.inbox_path))
        if cp.get("running"):
            info = cp["running"]
            if _alive(info["pid"]):
                return
            res = parse_attempt(Path(info["out"]))
            v = res.get("verdict") or {}
            if v.get("verdict") == "PASS":
                self.state["acked"] = info["end"]
                cp["fails"] = 0
                self.event("checkpoint_done", end=info["end"], acked=v.get("acked"),
                           summary=str(v.get("summary_vi", ""))[:300])
            else:
                cp["fails"] = cp.get("fails", 0) + 1
                self.event("checkpoint_failed", fails=cp["fails"], error=str(res.get("error"))[:200])
            cp["running"] = None
            return
        pending = total - self.state.get("acked", 0)
        if self.args.no_checkpoint or pending <= 0 or cp.get("fails", 0) >= 3:
            return
        if not force and pending < self.args.checkpoint_every:
            return
        if self.args.dry_run:
            return
        if not self.state.get("report"):
            from src.reporting import new_report_run
            run = new_report_run("autopilot-run")
            self.state["report"] = {"path": rel(run.report_path),
                                   "day_index": rel(run.report_path.parent.parent / "README.md")}
        cp["n"] = cp.get("n", 0) + 1
        out = self.dir / "checkpoints" / f"cp-{cp['n']:03d}.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        prompt = ap.checkpoint_prompt(run_dir=rel(self.dir), inbox=rel(self.inbox_path),
                                      start=self.state.get("acked", 0), end=total,
                                      report_path=self.state["report"]["path"],
                                      day_index=self.state["report"]["day_index"])
        cmd = [OPENCODE, "run", "--format", "json", "--agent", COORD_AGENT, "--model", COORD_MODEL,
               "--title", f"autopilot checkpoint {cp['n']}", prompt]
        with out.open("w") as fh:
            p = subprocess.Popen(cmd, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
        cp["running"] = {"pid": p.pid, "out": str(out), "end": total}
        for o in self.running_ids():
            self.rec(o)["checkpoint_during"] = True
        self.event("checkpoint_start", n=cp["n"], start=self.state.get("acked", 0), end=total)

    # ------------------------------------------------------------------ main loop
    def stop_reason(self, started: float) -> str | None:
        stop_file = self.dir / "STOP"
        if stop_file.exists():
            return "STOP file"
        if time.time() - started > self.args.max_hours * 3600:
            return f"hết {self.args.max_hours} giờ"
        if self.state.get("consecutive_failures", 0) >= self.args.max_consecutive_failures:
            return f"{self.state['consecutive_failures']} task lỗi/BLOCKED liên tiếp"
        return None

    def reload_queue(self) -> None:
        """Nạp task mới được thêm vào queue.jsonl khi đang chạy (coordinator thêm tay)."""
        try:
            for t in ap.load_queue(self.queue_path):
                if t.id not in self.tasks:
                    self.tasks[t.id] = t
                    self.event("queue_reloaded", task=t.id)
        except (OSError, ValueError) as exc:
            self.event("queue_reload_error", error=str(exc)[:200])

    def step(self, started: float) -> str | None:
        self.reload_queue()
        self._sync_new_tasks()
        self.poll()
        self.poll_planner(auto_accept=True)
        self.maybe_checkpoint()
        reason = self.stop_reason(started)
        if reason:
            return reason
        q = self.refresh_quota()
        free = self.args.workers - self.busy_slots()
        if q.action in ("stop", "wait"):
            return None if q.action == "wait" or self.busy_slots() else f"quota: {q.reason}"
        if free > 0:
            free -= self.resume_paused(free)
        status = self.status_of()
        scopes = [self.tasks[i].write_scope for i in self.running_ids() if i in self.tasks]
        for t in ap.ready_tasks(list(self.tasks.values()), status, running_scopes=scopes, slots=free):
            self.start_task(t)
            free -= 1
        pending_a = [i for i, s in self.status_of().items() if s == ap.STATUS_PENDING]
        pl = self.state["planner"]
        if (free > 0 and len(pending_a) < 2 * self.args.workers and not pl.get("running")
                and not pl.get("exhausted") and pl.get("rounds", 0) < self.args.max_refills):
            self.start_planner(initial=not self.tasks)
        if not self.busy_slots() and not pl.get("running"):
            ready_now = ap.ready_tasks(list(self.tasks.values()), self.status_of(), running_scopes=[], slots=1)
            paused = [i for i, s in self.status_of().items() if s == ap.STATUS_PAUSED]
            if not ready_now and not paused:
                if pl.get("exhausted") or pl.get("rounds", 0) >= self.args.max_refills:
                    return "queue cạn (planner không ra task mới)"
        return None

    def run(self) -> int:
        started = time.time()
        self.state.update(stopped=None, pid=os.getpid(), started_at=ap.now_iso())
        self.save()
        self.event("run_start", workers=self.args.workers, tasks=len(self.tasks), dry_run=self.args.dry_run)
        reason = None
        while True:
            reason = self.step(started)
            self.save()
            if reason or self.args.dry_run:
                break
            q = self.state["quota"]
            time.sleep(self.args.poll if q.get("action") != "wait" else max(self.args.poll, 300))
        if self.args.dry_run:
            self.event("dry_run_end", status=self.status_of())
            return 0
        self.event("draining", reason=reason, running=self.running_ids())
        while self.running_ids() or self.state["planner"].get("running"):
            self.poll()
            self.poll_planner(auto_accept=True)
            self.save()
            time.sleep(self.args.poll)
        deadline = time.time() + 1800
        while time.time() < deadline:
            self.maybe_checkpoint(force=True)
            self.save()
            cp = self.state["checkpoint"]
            done = self.state.get("acked", 0) >= len(ap.read_jsonl(self.inbox_path))
            if (done or cp.get("fails", 0) >= 3 or self.args.no_checkpoint) and not cp.get("running"):
                break
            time.sleep(self.args.poll)
        self.state["stopped"] = {"at": ap.now_iso(), "reason": reason}
        self.save()
        self.event("run_end", reason=reason)
        return 0


# ---------------------------------------------------------------------- CLI commands
def cmd_plan(args) -> int:
    a = Autopilot(Path(args.run_dir), args)
    a.start_planner(initial=True)
    a.save()
    pid = a.state["planner"]["running"]
    while True:
        new = a.poll_planner(auto_accept=False)
        if new is not None:
            break
        time.sleep(10)
    a.save()
    out = a.dir / "queue.proposed.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        for t in new:
            fh.write(json.dumps(t.to_dict(), ensure_ascii=False) + "\n")
    print(json.dumps({"planner": pid, "proposed": len(new), "file": rel(out)}, ensure_ascii=False))
    for t in new:
        print(f"{t.id} [{t.cls}] p{t.priority} {t.model:<26} {t.role:<16} {t.title[:70]}")
    return 0 if new else 1


def cmd_accept(args) -> int:
    run = Path(args.run_dir)
    prop = ap.load_queue(run / "queue.proposed.jsonl")
    existing = ap.load_queue(run / "queue.jsonl")
    issues = ap.validate_queue(existing + prop, pinned=ap.load_pinned_paths())
    if issues:
        print("\n".join(issues))
        return 1
    for t in prop:
        ap.append_jsonl(run / "queue.jsonl", t.to_dict())
    (run / "queue.proposed.jsonl").rename(run / f"queue.accepted-{int(time.time())}.jsonl")
    print(json.dumps({"accepted": len(prop), "total": len(existing) + len(prop)}))
    return 0


def cmd_approve(args) -> int:
    for tid in args.ids:
        ap.append_jsonl(Path(args.run_dir) / "approvals.jsonl",
                        {"id": tid, "approve": not args.reject, "ts": ap.now_iso(), "by": "user"})
    print(json.dumps({"ids": args.ids, "approve": not args.reject}))
    return 0


def cmd_status(args) -> int:
    run = Path(args.run_dir)
    st = json.loads((run / "state.json").read_text()) if (run / "state.json").is_file() else {}
    tasks = {t.id: t for t in ap.load_queue(run / "queue.jsonl")}
    counts: dict[str, int] = {}
    tok = {"input": 0, "output": 0, "cache_read": 0}
    for tid, r in (st.get("tasks") or {}).items():
        counts[r.get("status")] = counts.get(r.get("status"), 0) + 1
        for k in tok:
            tok[k] += int((r.get("tokens") or {}).get(k) or 0)
    pid = st.get("pid")
    alive = bool(pid and _alive(pid) and not st.get("stopped"))
    inbox = len(ap.read_jsonl(run / "inbox.jsonl"))
    summary = {"autopilot_alive": alive, "pid": pid, "counts": counts, "tokens_finished": tok,
               "quota": {k: st.get("quota", {}).get(k) for k in ("action", "reason", "until")},
               "inbox": inbox, "acked": st.get("acked", 0), "stopped": st.get("stopped"),
               "report": st.get("report")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.tasks:
        for tid, r in (st.get("tasks") or {}).items():
            t = tasks.get(tid)
            print(f"{tid:<8} {r.get('status'):<17} fb={r.get('feedback_rounds', 0)} "
                  f"{(t.model if t else ''):<26} {(t.title[:60] if t else '')}  {r.get('reason', '')[:80]}")
    return 0


def cmd_start(args) -> int:
    run = Path(args.run_dir).resolve()
    run.mkdir(parents=True, exist_ok=True)
    st = run / "state.json"
    if st.is_file():
        cur = json.loads(st.read_text())
        if cur.get("pid") and _alive(cur["pid"]) and not cur.get("stopped"):
            print(json.dumps({"error": "autopilot đang chạy", "pid": cur["pid"]}))
            return 2
    (run / "STOP").unlink(missing_ok=True)
    argv = [PY, __file__, "run", "--run-dir", str(run)]
    for k in ("workers", "max_hours", "floor_weekly", "floor_5h", "checkpoint_every", "max_feedback",
              "max_refills", "refill_size", "poll", "planner_model", "reviewer_model", "print_timeout",
              "max_consecutive_failures", "quota_every", "backend", "oc_model", "oc_providers", "focus"):
        argv += ["--" + k.replace("_", "-"), str(getattr(args, k))]
    if args.no_checkpoint:
        argv.append("--no-checkpoint")
    with (run / "autopilot.log").open("a") as log:
        p = subprocess.Popen(argv, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, start_new_session=True)
    print(json.dumps({"started": True, "pid": p.pid, "log": rel(run / "autopilot.log")}))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("run", "start", "plan", "status", "accept", "approve"):
        s = sub.add_parser(name)
        s.add_argument("--run-dir", required=True)
        if name == "approve":
            s.add_argument("ids", nargs="+")
            s.add_argument("--reject", action="store_true")
        if name == "status":
            s.add_argument("--tasks", action="store_true", help="liệt kê từng task")
        if name in ("run", "start", "plan"):
            s.add_argument("--workers", type=int, default=3)
            s.add_argument("--max-hours", type=float, default=48.0)
            s.add_argument("--floor-weekly", type=float, default=1.0, help="% quota tuần còn lại thì dừng")
            s.add_argument("--floor-5h", type=float, default=2.0, help="% quota 5 giờ còn lại thì chờ reset")
            s.add_argument("--checkpoint-every", type=int, default=3)
            s.add_argument("--no-checkpoint", action="store_true", help="DeepSeek tự đọc inbox, không gọi tự động")
            s.add_argument("--max-feedback", type=int, default=2)
            s.add_argument("--max-refills", type=int, default=20)
            s.add_argument("--refill-size", type=int, default=8)
            s.add_argument("--max-consecutive-failures", type=int, default=4)
            s.add_argument("--poll", type=int, default=20)
            s.add_argument("--quota-every", type=int, default=300)
            s.add_argument("--planner-model", default=ap.PLANNER_MODEL)
            s.add_argument("--reviewer-model", default=ap.REVIEWER_MODEL)
            s.add_argument("--print-timeout", default="45m")
            s.add_argument("--backend", choices=("agy", "opencode"), default="agy")
            s.add_argument("--focus", default="", help="ưu tiên bắt buộc cho planner")
            s.add_argument("--oc-providers", default="worker1,worker2,worker3", help="mỗi provider = một key xingchiapi")
            s.add_argument("--oc-model", default="codex/gpt-6.1-sol", help="model khi --backend opencode (xingchiapi)")
            s.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    if args.cmd == "run":
        return Autopilot(Path(args.run_dir), args).run()
    return {"start": cmd_start, "plan": cmd_plan, "status": cmd_status, "accept": cmd_accept,
            "approve": cmd_approve}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
