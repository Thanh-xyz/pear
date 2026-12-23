"""Autopilot: queue/cổng kiểm/quota và vòng lặp với worker giả (không gọi agy/opencode)."""
from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
import sys

import pytest

from src import autopilot as ap
from src import worker_brief as wb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _task(**kw) -> ap.Task:
    base = dict(id="AP001", title="t", objective="làm x", role="data_engineer",
                write_scope=["src/data_quality.py"], acceptance=["pytest pass"],
                checks=[".venv/bin/python -m pytest -q tests/test_data_quality.py"])
    base.update(kw)
    return ap.Task(**base)


# --------------------------------------------------------------------------- queue validation
def test_valid_task_passes():
    assert ap.validate_task(_task(), pinned=set()) == []


@pytest.mark.parametrize("scope,needle", [
    (["docs/templates/progress.md"], "tracking"),
    (["AGENTS.md"], "tracking"),
    ([".env"], "cấm"),
    (["../x.py"], "cấm"),
    (["/etc/passwd"], "cấm"),
])
def test_forbidden_scopes(scope, needle):
    issues = ap.validate_task(_task(write_scope=scope), pinned=set())
    assert any(needle in i for i in issues), issues


def test_pinned_file_requires_class_b():
    t = _task(write_scope=["src/labeling.py"])
    assert any("pin" in i for i in ap.validate_task(t, pinned={"src/labeling.py"}))
    assert not any("pin" in i for i in ap.validate_task(_task(write_scope=["src/labeling.py"], cls="B"),
                                                        pinned={"src/labeling.py"}))


@pytest.mark.parametrize("cmd,ok", [
    (".venv/bin/python -m pytest -q tests/test_x.py", True),
    (".venv/bin/python -m pytest -q tests/test_x.py::test_a -k foo", True),
    ("git diff --check src/a.py", True),
    (".venv/bin/python -m pytest -q; rm -rf /", False),
    ("rm -rf data", False),
    (".venv/bin/python scripts/collect_labels.py --live", False),
    ("git diff --check $(cat x)", False),
])
def test_check_allowlist(cmd, ok):
    assert ap.check_allowed(cmd) is ok


def test_non_allowlisted_check_needs_class_b():
    t = _task(checks=[".venv/bin/python scripts/run_heldout_eval.py"])
    assert any("allowlist" in i for i in ap.validate_task(t, pinned=set()))
    assert ap.validate_task(_task(checks=t.checks, cls="B"), pinned=set()) == []


def test_read_only_role_cannot_write():
    t = _task(role="qa_reviewer", access="write")
    assert any("chỉ đọc" in i for i in ap.validate_task(t, pinned=set()))


def test_queue_cycle_and_missing_dep():
    a = _task(id="AP001", deps=["AP002"])
    b = _task(id="AP002", deps=["AP001"], write_scope=["src/x.py"])
    c = _task(id="AP003", deps=["AP999"], write_scope=["src/y.py"])
    issues = ap.validate_queue([a, b, c], pinned=set())
    assert any("vòng" in i for i in issues)
    assert any("AP999" in i for i in issues)


def test_task_roundtrip_class_key():
    t = _task(cls="B")
    d = t.to_dict()
    assert d["class"] == "B" and "cls" not in d
    assert ap.Task.from_dict(d) == t


# --------------------------------------------------------------------------- scheduling
def test_paths_overlap_and_norm():
    assert ap.paths_overlap("src/", "src/a.py")
    assert ap.paths_overlap("./src/a.py", "src/a.py")
    assert not ap.paths_overlap("src/a.py", "src/ab.py")
    assert ap.scope_contains(["tests/"], "tests/test_a.py")
    assert not ap.scope_contains(["./.env"], "env")  # leading dot must be kept


def test_ready_tasks_respects_deps_scope_priority_slots():
    t1 = _task(id="AP001", priority=2, write_scope=["src/a.py"])
    t2 = _task(id="AP002", priority=1, write_scope=["src/a.py"])  # same scope as t1
    t3 = _task(id="AP003", priority=3, write_scope=["src/c.py"], deps=["AP009"])
    t4 = _task(id="AP004", priority=4, write_scope=["src/d.py"])
    status = {i: ap.STATUS_PENDING for i in ("AP001", "AP002", "AP003", "AP004")}
    status["AP009"] = ap.STATUS_RUNNING
    got = ap.ready_tasks([t1, t2, t3, t4], status, running_scopes=[], slots=3)
    assert [t.id for t in got] == ["AP002", "AP004"]
    got = ap.ready_tasks([t1, t4], status, running_scopes=[["src/d.py"]], slots=3)
    assert [t.id for t in got] == ["AP001"]
    assert ap.ready_tasks([t1], status, running_scopes=[], slots=0) == []


def test_initial_status_classes():
    assert ap.initial_status(_task(cls="A"), set()) == ap.STATUS_PENDING
    assert ap.initial_status(_task(cls="B"), set()) == ap.STATUS_WAITING
    assert ap.initial_status(_task(cls="B"), {"AP001"}) == ap.STATUS_PENDING
    assert ap.initial_status(_task(cls="C"), {"AP001"}) == ap.STATUS_NEVER


# --------------------------------------------------------------------------- quota
USAGE = ("Gemini Models\tWeekly Limit Remaining\t38%\t2026-12-23T02:23:03Z\n"
         "Gemini Models\tFive Hour Limit Remaining\t66%\t2026-12-18T07:27:34Z\n"
         "Claude and GPT models\tWeekly Limit Remaining\t50%\t2026-12-23T02:32:16Z\n")


def test_parse_usage_and_decisions():
    u = ap.parse_agy_usage(USAGE)
    assert u["gemini"]["weekly"]["pct"] == 38 and u["gemini"]["five_hour"]["pct"] == 66
    assert ap.quota_decision(u, floor_weekly=1, floor_5h=2).action == "go"
    assert ap.quota_decision(u, floor_weekly=40, floor_5h=2).action == "stop"
    w = ap.quota_decision(u, floor_weekly=1, floor_5h=70)
    assert w.action == "wait" and w.until == "2026-12-18T07:27:34Z"
    assert ap.quota_decision({}, floor_weekly=1, floor_5h=2).action == "unknown"


# --------------------------------------------------------------------------- gate helpers
def test_changed_since_and_scope_violations():
    before = {"src/a.py": "h1", "notes.md": "u1"}
    after = {"src/a.py": "h2", "notes.md": "u1", "src/b.py": "h3", "data/processed/x": "z",
             "tests/test_b.py": "t"}
    changed = ap.changed_since(before, after)
    assert changed == ["data/processed/x", "src/a.py", "src/b.py", "tests/test_b.py"]
    bad = ap.scope_violations(changed, ["src/a.py"], [["tests/"]])
    assert bad == ["src/b.py"]
    assert ap.changed_since({"x": "1"}, {}) == ["x"]  # reverted/deleted counts as change


def test_run_checks_rejects_non_allowlisted():
    res = ap.run_checks(["echo hi"])
    assert res[0]["ok"] is False and "allowlist" in res[0]["tail"]


# --------------------------------------------------------------------------- briefs
def test_compact_brief_does_not_require_templates():
    b = ap.worker_brief(_task(context_vi="next-steps.md:12 — việc X"), artifact_dir="data/processed/a")
    assert "KHÔNG đọc toàn bộ docs/templates" in b
    assert "`docs/templates/progress.md`" not in b.split("## Phạm vi ghi")[0].split("Đọc trước")[1]
    assert "next-steps.md:12" in b and "src/data_quality.py" in b
    full = wb.build_brief(task_id="T1", role="data_engineer", objective="x")
    assert "`docs/templates/progress.md`" in full  # legacy behaviour unchanged


def test_result_schema_covers_contract():
    s = wb.result_json_schema()
    assert set(s["required"]) == set(wb.REQUIRED_RESULT_FIELDS)
    p = ap.planner_result_schema()
    assert "tasks" in p["required"]
    assert set(ap.queue_task_schema()["properties"]["model"]["enum"]) == ap.WORKER_MODELS


# --------------------------------------------------------------------------- agy envelope parsing
def test_parse_agy_attempt(tmp_path):
    wr = importlib.import_module("worker_run")
    ok = {"task_id": "S1", "status": "completed", "verdict": "PASS"}
    f = tmp_path / "a.jsonl"
    f.write_text("warning: x\n" + json.dumps({
        "conversation_id": "c1", "status": "SUCCESS", "response": "{}", "structured_output": ok,
        "usage": {"input_tokens": 10, "output_tokens": 2, "thinking_tokens": 3, "cache_read_tokens": 7}}))
    r = wr.parse_agy_attempt(f)
    assert r["session_id"] == "c1" and r["verdict"] == ok and r["finished_stop"]
    assert r["tokens"] == {"input": 10, "output": 5, "cache_read": 7}

    f.write_text(json.dumps({"conversation_id": "c2", "status": "ERROR",
                             "error": "RESOURCE_EXHAUSTED: quota exceeded", "usage": {}}))
    r = wr.parse_agy_attempt(f)
    assert wr.is_quota_error(r["error"]) and not wr.is_provider_error(r["error"])

    f.write_text("Error: 503 Service Unavailable\n")
    r = wr.parse_agy_attempt(f)
    assert r["session_id"] is None and wr.is_provider_error(r["error"])


# --------------------------------------------------------------------------- engine with fake workers
def _args(**kw):
    base = dict(workers=3, max_hours=1.0, floor_weekly=1.0, floor_5h=2.0, checkpoint_every=99,
                no_checkpoint=True, max_feedback=1, max_refills=0, refill_size=4,
                max_consecutive_failures=4, poll=0, quota_every=9999, planner_model=ap.PLANNER_MODEL,
                reviewer_model=ap.REVIEWER_MODEL, print_timeout="1m", dry_run=False)
    base.update(kw)
    return argparse.Namespace(**base)


class FakeWorld:
    """Stands in for agy workers: scripted results per worker id, no subprocess."""

    def __init__(self, script):
        self.script = script  # worker_id -> list of (state, result)
        self.launched: list[tuple[str, bool]] = []
        self.calls: dict[str, int] = {}
        self.current: dict[str, tuple[str, dict]] = {}

    def launch(self, *, task_id, session=None, prompt=None, **kw):
        n = self.calls.get(task_id, 0)
        self.calls[task_id] = n + 1
        self.launched.append((task_id, bool(prompt)))
        seq = self.script[task_id]
        self.current[task_id] = seq[min(n, len(seq) - 1)]
        return True


@pytest.fixture
def engine(tmp_path, monkeypatch):
    mod = importlib.import_module("autopilot")

    def make(tasks, script, **kw):
        run = tmp_path / "run"
        run.mkdir()
        for t in tasks:
            ap.append_jsonl(run / "queue.jsonl", t.to_dict())
        world = FakeWorld(script)
        a = mod.Autopilot(run, _args(**kw))
        monkeypatch.setattr(a, "launch", world.launch)
        monkeypatch.setattr(a, "worker_row", lambda wid: {"state": world.current[wid][0]})
        monkeypatch.setattr(a, "worker_result", lambda wid: world.current.get(wid, ("", {}))[1])
        monkeypatch.setattr(a, "worker_state", lambda wid: {"tokens": {"input": 1}, "session_id": "s"})
        monkeypatch.setattr(a, "refresh_quota", lambda force=False: ap.QuotaDecision("go", "ok"))
        monkeypatch.setattr(mod.ap, "git_dirty_snapshot", lambda root=None: {})
        monkeypatch.setattr(mod.ap, "run_checks", lambda cmds, **k: [
            {"cmd": c, "ok": True, "exit": 0, "tail": "", "seconds": 0.1} for c in cmds])
        return a, world

    return make


def _res(tid, verdict="PASS", **kw):
    r = {"task_id": tid, "role": "data_engineer", "status": "completed", "verdict": verdict,
         "summary_vi": "ok", "proposal_vi": "", "files_changed": [], "evidence": ["x"], "risks": [],
         "next_step_vi": "", "templates_delta": {k: "x" for k in wb.REQUIRED_DELTA_FIELDS}}
    r.update(kw)
    return r


def _drive(a, steps=10):
    import time as _t
    start = _t.time()
    for _ in range(steps):
        reason = a.step(start)
        if reason:
            return reason
    return None


def test_engine_runs_three_in_parallel_then_finishes(engine):
    tasks = [_task(id=f"AP00{i}", write_scope=[f"src/m{i}.py"], review=False) for i in range(1, 5)]
    script = {t.id: [("DONE", _res(t.id))] for t in tasks}
    a, world = engine(tasks, script)
    a.step(0 + __import__("time").time())
    assert len(world.launched) == 3  # 3 slots
    reason = _drive(a)
    assert {r["status"] for r in a.state["tasks"].values()} == {ap.STATUS_DONE}
    assert len(ap.read_jsonl(a.inbox_path)) == 4
    assert reason and "queue cạn" in reason


def test_engine_review_blocked_sends_feedback_then_passes(engine):
    t = _task(id="AP001", review=True)
    script = {"AP001": [("DONE", _res("AP001"))],
              "AP001-R1": [("DONE", _res("AP001-R1", verdict="BLOCKED", proposal_vi="sửa dòng 3"))],
              "AP001-R2": [("DONE", _res("AP001-R2", verdict="PASS"))]}
    a, world = engine([t], script)
    import src.autopilot as sap
    # the task changes its own file so review is needed
    snaps = iter([{}, {"src/data_quality.py": "h1"}, {"src/data_quality.py": "h1"},
                  {"src/data_quality.py": "h2"}])
    sys.modules["autopilot"].ap.git_dirty_snapshot = lambda root=None: next(snaps)
    _drive(a)
    r = a.state["tasks"]["AP001"]
    assert r["status"] == ap.STATUS_DONE and r["feedback_rounds"] == 1
    assert ("AP001", True) in world.launched  # resumed with feedback prompt
    assert sap is ap


def test_engine_scope_violation_blocks_without_feedback(engine):
    t = _task(id="AP001")
    a, world = engine([t], {"AP001": [("DONE", _res("AP001"))]})
    snaps = iter([{}, {"src/other.py": "x"}])
    sys.modules["autopilot"].ap.git_dirty_snapshot = lambda root=None: next(snaps)
    _drive(a, steps=3)
    r = a.state["tasks"]["AP001"]
    assert r["status"] == ap.STATUS_BLOCKED and "src/other.py" in r["reason"]
    assert world.launched == [("AP001", False)]  # no feedback asking to revert


def test_engine_class_b_waits_for_approval(engine):
    t = _task(id="AP001", cls="B", review=False)
    a, world = engine([t], {"AP001": [("DONE", _res("AP001"))]})
    _drive(a, steps=2)
    assert world.launched == [] and a.state["tasks"]["AP001"]["status"] == ap.STATUS_WAITING
    ap.append_jsonl(a.approvals_path, {"id": "AP001", "approve": True})
    _drive(a, steps=3)
    assert a.state["tasks"]["AP001"]["status"] == ap.STATUS_DONE


def test_engine_quota_pause_and_resume(engine):
    t = _task(id="AP001", review=False)
    a, world = engine([t], {"AP001": [("PROVIDER_DOWN", {}), ("DONE", _res("AP001"))]})
    import time as _t
    a.step(_t.time())  # launch
    a.poll()
    assert a.state["tasks"]["AP001"]["status"] == ap.STATUS_PAUSED
    _drive(a, steps=3)
    assert a.state["tasks"]["AP001"]["status"] == ap.STATUS_DONE
    assert world.calls["AP001"] == 2


def test_engine_stop_file(engine):
    t = _task(id="AP001", review=False)
    a, world = engine([t], {"AP001": [("DONE", _res("AP001"))]})
    (a.dir / "STOP").write_text("")
    import time as _t
    assert a.step(_t.time()) == "STOP file"
    assert world.launched == []


def test_engine_empty_run_plans_and_auto_accepts_class_a(engine):
    planned = [_task(id="AP101", write_scope=["src/p1.py"], review=False).to_dict(),
               _task(id="AP102", cls="B", write_scope=["src/p2.py"], review=False).to_dict()]
    plan = {"task_id": "PLAN", "status": "completed", "verdict": "PASS", "summary_vi": "x", "tasks": planned}
    a, world = engine([], {"PLAN-01": [("DONE", plan)], "PLAN-02": [("DONE", {**plan, "tasks": []})],
                           "AP101": [("DONE", _res("AP101"))]}, max_refills=2)
    reason = _drive(a, steps=8)
    st = a.state["tasks"]
    assert world.launched[0] == ("PLAN-01", False)
    assert st["AP101"]["status"] == ap.STATUS_DONE  # class A ran without any accept step
    assert st["AP102"]["status"] == ap.STATUS_WAITING  # class B still waits
    assert len(ap.load_queue(a.queue_path)) == 2
    assert reason and "queue cạn" in reason
