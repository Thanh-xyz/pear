"""Offline unit/integration tests for scripts/worker_run.py and scripts/worker_status.py."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import worker_run as wr  # noqa: E402
import worker_status as ws  # noqa: E402


def _make_args(tasks_dir: Path, brief: Path, **overrides) -> argparse.Namespace:
    base = dict(
        task="T99",
        agent="data_engineer",
        brief=str(brief),
        backend="agy",
        model="",
        variant="",
        effort="",
        access="write",
        agy_write_flags="--mode accept-edits",
        print_timeout="45m",
        schema_file="",
        prompt_file="",
        session=None,
        tasks_dir=str(tasks_dir),
        max_attempts=3,
        max_hours=1.0,
        backoff=5,
        backoff_max=20,
    )
    base.update(overrides)
    return argparse.Namespace(**base)


def _fake_popen_factory(outcomes: list[tuple[int, str]], seen_cmds: list[list[str]]):
    """Return a fake subprocess.Popen that writes predetermined stdout and exits."""
    idx = {"i": 0}

    class FakeProc:
        def __init__(self, cmd, cwd=None, stdout=None, stderr=None, stdin=None, start_new_session=False):
            seen_cmds.append(list(cmd))
            rc, content = outcomes[min(idx["i"], len(outcomes) - 1)]
            idx["i"] += 1
            self.pid = 40000 + idx["i"]
            self.returncode = rc
            if stdout is not None:
                stdout.write(content)
                stdout.flush()

        def poll(self):
            return self.returncode

    return FakeProc


# --------------------------------------------------------------------------- write_json_atomic
def test_write_json_atomic_creates_and_replaces_without_tmp(tmp_path: Path):
    target = tmp_path / "state.json"
    wr.write_json_atomic(target, {"k": "tiếng Việt", "n": 1})
    assert json.loads(target.read_text(encoding="utf-8")) == {"k": "tiếng Việt", "n": 1}
    assert not target.with_suffix(".json.tmp").exists()

    wr.write_json_atomic(target, {"k": "updated", "n": 2})
    assert json.loads(target.read_text(encoding="utf-8")) == {"k": "updated", "n": 2}
    assert not target.with_suffix(".json.tmp").exists()


# --------------------------------------------------------------------------- classification
@pytest.mark.parametrize("msg,expected", [
    ("ResourceExhausted: quota exceeded", "provider.quota"),
    ("You are out of credits", "provider.quota"),
    ("Daily limit reached for model", "provider.quota"),
    ("HTTP 429 rate limit", "provider.transient"),
    ("503 Service Unavailable", "provider.transient"),
    ("502 Bad Gateway", "provider.transient"),
    ("504 gateway timed out", "provider.transient"),
    ("Server overloaded, please try again", "provider.transient"),
    ("deadline exceeded", "provider.transient"),
    ("SyntaxError in script", "worker.error"),
])
def test_classify_messages(msg: str, expected: str):
    assert wr._classify(msg) == expected


def test_is_quota_and_is_provider_error():
    assert wr.is_quota_error({"type": "provider.quota"}) is True
    assert wr.is_quota_error({"type": "provider.transient"}) is False
    assert wr.is_quota_error(None) is False

    assert wr.is_provider_error({"status": 503}) is True
    assert wr.is_provider_error({"status": 429}) is True
    assert wr.is_provider_error({"type": "provider.transient"}) is True
    assert wr.is_provider_error({"type": "provider.quota"}) is False
    assert wr.is_provider_error({"type": "worker.error"}) is False
    assert wr.is_provider_error(None) is False


# --------------------------------------------------------------------------- parse_attempt (opencode)
def test_parse_attempt_missing_file(tmp_path: Path):
    res = wr.parse_attempt(tmp_path / "missing.jsonl")
    assert res == {
        "session_id": None,
        "verdict": None,
        "finished_stop": False,
        "error": None,
        "tokens": {"input": 0, "output": 0, "cache_read": 0},
    }


def test_parse_attempt_ignores_tool_output_and_clears_prior_error(tmp_path: Path):
    log = tmp_path / "attempt01.jsonl"
    lines = [
        "not json at all",
        json.dumps({"sessionID": "ses-abc", "type": "error", "error": {"status": 503, "message": "503"}}),
        # tool output printing schema-like JSON must be ignored
        json.dumps({"sessionID": "ses-abc", "type": "tool_result",
                    "part": {"text": '{"verdict": "FAIL", "status": "failed"}'}}),
        json.dumps({"sessionID": "ses-abc", "type": "text",
                    "part": {"text": 'Done:\n```json\n{"verdict": "PASS", "status": "completed", "summary_vi": "ok"}\n```'}}),
        json.dumps({"sessionID": "ses-abc", "type": "step_finish",
                    "part": {"reason": "stop", "tokens": {"input": 100, "output": 25, "cache": {"read": 40}}}}),
    ]
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    res = wr.parse_attempt(log)
    assert res["session_id"] == "ses-abc"
    assert res["verdict"]["verdict"] == "PASS"
    assert res["finished_stop"] is True
    assert res["error"] is None
    assert res["tokens"] == {"input": 100, "output": 25, "cache_read": 40}


def test_parse_attempt_keeps_error_without_stop(tmp_path: Path):
    log = tmp_path / "attempt01.jsonl"
    log.write_text(
        json.dumps({"sessionID": "ses-1", "type": "error", "error": {"status": 503, "message": "503"}}) + "\n",
        encoding="utf-8",
    )
    res = wr.parse_attempt(log)
    assert res["session_id"] == "ses-1"
    assert res["finished_stop"] is False
    assert res["error"] == {"status": 503, "message": "503"}


# --------------------------------------------------------------------------- parse_agy_attempt (agy)
def test_parse_agy_attempt_missing_and_non_json(tmp_path: Path):
    missing = wr.parse_agy_attempt(tmp_path / "nope.jsonl")
    assert missing["error"] == {"message": "no output file"}

    crash = tmp_path / "crash.jsonl"
    crash.write_text("fatal: 429 Too Many Requests\n", encoding="utf-8")
    res = wr.parse_agy_attempt(crash)
    assert res["error"]["type"] == "provider.transient"
    assert "429" in res["error"]["message"]


def test_parse_agy_attempt_success_structured_output_and_warnings(tmp_path: Path):
    out = tmp_path / "attempt01.jsonl"
    envelope = {
        "conversation_id": "conv-123",
        "status": "SUCCESS",
        "usage": {"input_tokens": 50, "output_tokens": 20, "thinking_tokens": 10, "cache_read_tokens": 5},
        "structured_output": {"task_id": "AP004", "verdict": "PASS", "status": "completed", "summary_vi": "ok"},
        "response": "ignored",
    }
    out.write_text("WARNING: update check skipped\n" + json.dumps(envelope) + "\n", encoding="utf-8")
    res = wr.parse_agy_attempt(out)
    assert res["session_id"] == "conv-123"
    assert res["finished_stop"] is True
    assert res["error"] is None
    assert res["verdict"]["verdict"] == "PASS"
    assert res["tokens"] == {"input": 50, "output": 30, "cache_read": 5}


def test_parse_agy_attempt_fallback_to_response_and_error_classification(tmp_path: Path):
    resp_only = tmp_path / "resp.jsonl"
    resp_only.write_text(json.dumps({
        "conversation_id": "conv-2",
        "status": "SUCCESS",
        "usage": {},
        "response": 'Result: {"verdict": "WARN", "status": "completed"}',
    }), encoding="utf-8")
    res = wr.parse_agy_attempt(resp_only)
    assert res["verdict"] == {"verdict": "WARN", "status": "completed"}

    quota_err = tmp_path / "quota.jsonl"
    quota_err.write_text(json.dumps({
        "conversation_id": "conv-3",
        "status": "ERROR",
        "usage": {},
        "error": "RESOURCE_EXHAUSTED: quota exceeded",
    }), encoding="utf-8")
    qres = wr.parse_agy_attempt(quota_err)
    assert qres["finished_stop"] is False
    assert qres["error"]["type"] == "provider.quota"


def test_parse_agy_attempt_ignores_empty_and_partial_json_lines(tmp_path: Path):
    partial_only = tmp_path / "partial.jsonl"
    partial_only.write_text("\n   \n{\"conversation_id\": \"conv-cut\", \"status\":\n", encoding="utf-8")
    res_only = wr.parse_agy_attempt(partial_only)
    assert res_only["verdict"] is None
    assert res_only["error"] is not None

    mixed = tmp_path / "mixed.jsonl"
    valid_env = json.dumps({
        "conversation_id": "conv-ok",
        "status": "SUCCESS",
        "usage": {"input_tokens": 5, "output_tokens": 3},
        "structured_output": {"task_id": "AP016", "verdict": "PASS", "status": "completed", "summary_vi": "ok"},
    })
    mixed.write_text("\n  \n{\"broken\": [1, 2\n" + valid_env + "\n", encoding="utf-8")
    res_mixed = wr.parse_agy_attempt(mixed)
    assert res_mixed["session_id"] == "conv-ok"
    assert res_mixed["verdict"]["verdict"] == "PASS"
    assert res_mixed["error"] is None


# --------------------------------------------------------------------------- build_cmd
def test_build_cmd_agy_and_opencode(tmp_path: Path):
    brief = tmp_path / "brief.md"
    brief.write_text("hi", encoding="utf-8")

    # agy write with schema, effort, conversation
    args_agy = _make_args(tmp_path, brief, backend="agy", effort="high",
                          schema_file="/tmp/schema.json", access="write",
                          agy_write_flags="--mode accept-edits")
    cmd = wr.build_cmd(args_agy, "conv-9", "hello", "gemini-4-hydrogen-medium")
    assert cmd[1:5] == ["-p", "hello", "--output-format", "json"]
    assert "--json-schema" in cmd and "/tmp/schema.json" in cmd
    assert "--effort" in cmd and "high" in cmd
    assert "--conversation" in cmd and "conv-9" in cmd
    assert "--mode" in cmd and "accept-edits" in cmd
    assert "--sandbox" not in cmd

    # agy read without session
    args_read = _make_args(tmp_path, brief, backend="agy", access="read")
    cmd_read = wr.build_cmd(args_read, None, "hello", "gemini-4-neon-medium")
    assert "--sandbox" in cmd_read
    assert "--conversation" not in cmd_read
    assert "--mode" not in cmd_read

    # opencode new vs resume
    args_oc = _make_args(tmp_path, brief, backend="opencode", task="T10")
    cmd_new = wr.build_cmd(args_oc, None, "p1", "codex/gpt-6.3-astra#high")
    assert "--title" in cmd_new and "T10 data_engineer" in cmd_new and cmd_new[-1] == "p1"
    cmd_res = wr.build_cmd(args_oc, "ses-7", "p2", "codex/gpt-6.3-astra#high")
    assert "--session" in cmd_res and "ses-7" in cmd_res and cmd_res[-1] == "p2"


# --------------------------------------------------------------------------- supervise
def test_supervise_agy_retries_503_then_done_same_session(tmp_path: Path, monkeypatch):
    brief = tmp_path / "brief.md"
    brief.write_text("Do work", encoding="utf-8")
    tasks_dir = tmp_path / "tasks"
    seen_cmds: list[list[str]] = []
    sleeps: list[float] = []

    err_env = json.dumps({"conversation_id": "conv-503", "status": "ERROR",
                          "usage": {"input_tokens": 10}, "error": "503 Service Unavailable"})
    ok_env = json.dumps({
        "conversation_id": "conv-503",
        "status": "SUCCESS",
        "usage": {"input_tokens": 20, "output_tokens": 15},
        "structured_output": {"task_id": "T99", "verdict": "PASS", "status": "completed", "summary_vi": "done"},
    })
    monkeypatch.setattr(wr.subprocess, "Popen", _fake_popen_factory([(1, err_env), (0, ok_env)], seen_cmds))
    monkeypatch.setattr(wr.time, "sleep", lambda s: sleeps.append(s))

    args = _make_args(tasks_dir, brief, backend="agy", backoff=3, backoff_max=10)
    rc = wr.supervise(args)

    assert rc == 0
    assert len(seen_cmds) == 2
    assert "--conversation" not in seen_cmds[0]
    assert "--conversation" in seen_cmds[1] and "conv-503" in seen_cmds[1]
    assert sleeps == [3]

    tdir = tasks_dir / "T99"
    state = json.loads((tdir / "state.json").read_text(encoding="utf-8"))
    assert state["state"] == "DONE"
    assert state["attempt"] == 2
    assert state["session_id"] == "conv-503"
    assert state["last_error"] is None
    assert state["attempt_files"] == ["attempt01.jsonl", "attempt02.jsonl"]
    assert state["tokens"]["input"] == 30
    assert json.loads((tdir / "result.json").read_text(encoding="utf-8"))["verdict"] == "PASS"
    assert (tdir / ".done").read_text(encoding="utf-8") == "DONE\n"
    assert (tdir / "result.schema.json").is_file()


def test_supervise_agy_stops_immediately_on_quota_error(tmp_path: Path, monkeypatch):
    brief = tmp_path / "brief.md"
    brief.write_text("Do work", encoding="utf-8")
    tasks_dir = tmp_path / "tasks"
    seen_cmds: list[list[str]] = []
    sleeps: list[float] = []

    quota_env = json.dumps({"conversation_id": "conv-q", "status": "ERROR",
                            "usage": {}, "error": "ResourceExhausted: quota exceeded"})
    monkeypatch.setattr(wr.subprocess, "Popen", _fake_popen_factory([(1, quota_env)], seen_cmds))
    monkeypatch.setattr(wr.time, "sleep", lambda s: sleeps.append(s))

    args = _make_args(tasks_dir, brief, backend="agy", max_attempts=5)
    rc = wr.supervise(args)

    assert rc == 1
    assert len(seen_cmds) == 1  # no blind retry
    assert sleeps == []
    tdir = tasks_dir / "T99"
    state = json.loads((tdir / "state.json").read_text(encoding="utf-8"))
    assert state["state"] == "PROVIDER_DOWN"
    assert (tdir / ".done").read_text(encoding="utf-8") == "PROVIDER_DOWN\n"


def test_supervise_opencode_retries_503_then_done(tmp_path: Path, monkeypatch):
    brief = tmp_path / "brief.md"
    brief.write_text("Do work", encoding="utf-8")
    tasks_dir = tmp_path / "tasks"
    seen_cmds: list[list[str]] = []

    att1 = json.dumps({"sessionID": "ses-oc", "type": "error",
                       "error": {"status": 503, "message": "503 overloaded"}}) + "\n"
    att2 = "\n".join([
        json.dumps({"sessionID": "ses-oc", "type": "text",
                    "part": {"text": '{"verdict": "PASS", "status": "completed", "summary_vi": "ok"}'}}),
        json.dumps({"sessionID": "ses-oc", "type": "step_finish",
                    "part": {"reason": "stop", "tokens": {"input": 5, "output": 2}}}),
    ]) + "\n"

    monkeypatch.setattr(wr.subprocess, "Popen", _fake_popen_factory([(1, att1), (0, att2)], seen_cmds))
    monkeypatch.setattr(wr.time, "sleep", lambda _s: None)

    args = _make_args(tasks_dir, brief, backend="opencode", variant="high", max_attempts=3)
    rc = wr.supervise(args)

    assert rc == 0
    assert len(seen_cmds) == 2
    assert "--session" in seen_cmds[1] and "ses-oc" in seen_cmds[1]
    state = json.loads((tasks_dir / "T99" / "state.json").read_text(encoding="utf-8"))
    assert state["state"] == "DONE"
    assert state["model"].endswith("#high")


def test_supervise_worker_error_fails_without_retry(tmp_path: Path, monkeypatch):
    brief = tmp_path / "brief.md"
    brief.write_text("Do work", encoding="utf-8")
    tasks_dir = tmp_path / "tasks"
    seen_cmds: list[list[str]] = []

    # Pre-existing attempt01.jsonl to also verify relaunch offset numbering
    tdir = tasks_dir / "T99"
    tdir.mkdir(parents=True)
    (tdir / "attempt01.jsonl").write_text("old\n", encoding="utf-8")

    monkeypatch.setattr(wr.subprocess, "Popen", _fake_popen_factory([(2, "invalid flag --foo\n")], seen_cmds))
    monkeypatch.setattr(wr.time, "sleep", lambda _s: None)

    args = _make_args(tasks_dir, brief, backend="agy", max_attempts=4)
    rc = wr.supervise(args)

    assert rc == 1
    assert len(seen_cmds) == 1
    state = json.loads((tdir / "state.json").read_text(encoding="utf-8"))
    assert state["state"] == "FAILED"
    assert state["attempt_files"] == ["attempt02.jsonl"]


def test_supervise_agy_stops_at_max_attempts_on_consecutive_503(tmp_path: Path, monkeypatch):
    brief = tmp_path / "brief.md"
    brief.write_text("Do work", encoding="utf-8")
    tasks_dir = tmp_path / "tasks"
    seen_cmds: list[list[str]] = []
    sleeps: list[float] = []

    err_env = json.dumps({"conversation_id": "conv-503", "status": "ERROR",
                          "usage": {"input_tokens": 4}, "error": "503 Service Unavailable"})
    monkeypatch.setattr(wr.subprocess, "Popen", _fake_popen_factory([(1, err_env)] * 3, seen_cmds))
    monkeypatch.setattr(wr.time, "sleep", lambda s: sleeps.append(s))

    args = _make_args(tasks_dir, brief, backend="agy", max_attempts=3, backoff=2, backoff_max=10)
    rc = wr.supervise(args)

    assert rc == 1
    assert len(seen_cmds) == 3
    assert sleeps == [2, 4]
    state = json.loads((tasks_dir / "T99" / "state.json").read_text(encoding="utf-8"))
    assert state["attempt"] == 3
    assert state["state"] == "PROVIDER_DOWN"
    assert (tasks_dir / "T99" / ".done").read_text(encoding="utf-8") == "PROVIDER_DOWN\n"


# --------------------------------------------------------------------------- launch
def test_launch_spawns_detached_and_guards_duplicate_or_missing_brief(tmp_path: Path, monkeypatch, capsys):
    tasks_dir = tmp_path / "tasks"
    brief = tmp_path / "brief.md"

    # Missing brief -> 2
    rc_missing = wr.launch(_make_args(tasks_dir, brief))
    assert rc_missing == 2
    assert "brief not found" in capsys.readouterr().out

    brief.write_text("brief", encoding="utf-8")
    seen_cmds: list[list[str]] = []
    monkeypatch.setattr(wr.subprocess, "Popen", _fake_popen_factory([(0, "")], seen_cmds))
    rc_ok = wr.launch(_make_args(tasks_dir, brief))
    assert rc_ok == 0
    out = json.loads(capsys.readouterr().out)
    assert out["launched"] is True
    assert len(seen_cmds) == 1

    # Existing running state -> 2
    tdir = tasks_dir / "T99"
    wr.write_json_atomic(tdir / "state.json", {"state": "RUNNING", "supervisor_pid": 12345})
    monkeypatch.setattr(wr, "_alive", lambda pid: pid == 12345)
    rc_dup = wr.launch(_make_args(tasks_dir, brief))
    assert rc_dup == 2
    assert "already running" in capsys.readouterr().out


def test_launch_passes_start_new_session_and_flags(tmp_path: Path, monkeypatch, capsys):
    tasks_dir = tmp_path / "tasks"
    brief = tmp_path / "brief.md"
    brief.write_text("brief", encoding="utf-8")
    captured: list[tuple[list[str], dict]] = []

    class _DummyProc:
        pid = 42424

    def _fake_popen(cmd, **kwargs):
        captured.append((list(cmd), kwargs))
        return _DummyProc()

    monkeypatch.setattr(wr.subprocess, "Popen", _fake_popen)
    args = _make_args(tasks_dir, brief, backend="agy", max_attempts=7, max_hours=2.5)
    rc = wr.launch(args)

    assert rc == 0
    assert json.loads(capsys.readouterr().out)["launched"] is True
    assert len(captured) == 1
    cmd, kwargs = captured[0]
    assert kwargs.get("start_new_session") is True
    assert cmd[cmd.index("--backend") + 1] == "agy"
    assert cmd[cmd.index("--max-attempts") + 1] == "7"
    assert cmd[cmd.index("--max-hours") + 1] == "2.5"


# --------------------------------------------------------------------------- worker_status
def test_worker_status_report_all_states_and_launch_keyerror_regression(tmp_path: Path, monkeypatch):
    tasks_dir = tmp_path / "tasks"
    fresh_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    old_iso = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=500)).strftime("%Y-%m-%dT%H:%M:%SZ")
    monkeypatch.setattr(ws, "_alive", lambda pid: pid == 111)

    # 1) Just after launch: supervisor.log exists, state.json not yet written (STARTING) -> no KeyError
    t_start = tasks_dir / "T01"
    t_start.mkdir(parents=True)
    (t_start / "supervisor.log").write_text("booting\n", encoding="utf-8")
    r_start = ws.report(tasks_dir, "T01")
    assert r_start["state"] == "STARTING"
    assert r_start["verdict"] is None
    assert r_start["summary_vi"] == ""
    assert r_start["last_error"] is None

    # 2) RUNNING with fresh heartbeat and alive pid (initial state without result.json)
    t_run = tasks_dir / "T02"
    t_run.mkdir()
    wr.write_json_atomic(t_run / "state.json", {
        "state": "RUNNING", "supervisor_pid": 111, "updated_at": fresh_iso,
        "attempt": 1, "session_id": "conv-2", "last_error": None,
    })
    assert ws.report(tasks_dir, "T02")["state"] == "RUNNING"

    # 3) RETRY_WAIT with alive pid
    t_wait = tasks_dir / "T03"
    t_wait.mkdir()
    wr.write_json_atomic(t_wait / "state.json", {
        "state": "RETRY_WAIT", "supervisor_pid": 111, "updated_at": fresh_iso,
        "attempt": 1, "next_retry_at": fresh_iso, "last_error": {"status": 503, "message": "busy"},
    })
    r_wait = ws.report(tasks_dir, "T03")
    assert r_wait["state"] == "RETRY_WAIT"
    assert r_wait["last_error"] == "503 busy"

    # 4) DONE with result.json
    t_done = tasks_dir / "T04"
    t_done.mkdir()
    wr.write_json_atomic(t_done / "state.json", {
        "state": "DONE", "supervisor_pid": 999, "updated_at": old_iso, "attempt": 2, "session_id": "s4",
    })
    wr.write_json_atomic(t_done / "result.json", {
        "verdict": "PASS", "status": "completed", "summary_vi": "hoàn tất", "files_changed": ["a.py"],
    })
    r_done = ws.report(tasks_dir, "T04")
    assert r_done["state"] == "DONE"
    assert r_done["verdict"] == "PASS"
    assert r_done["files_changed"] == ["a.py"]

    # 5) FAILED & PROVIDER_DOWN
    t_fail = tasks_dir / "T05"
    t_fail.mkdir()
    wr.write_json_atomic(t_fail / "state.json", {
        "state": "FAILED", "supervisor_pid": 999, "updated_at": old_iso,
        "attempt": 1, "last_error": {"message": "boom"},
    })
    assert ws.report(tasks_dir, "T05")["state"] == "FAILED"

    t_pdown = tasks_dir / "T06"
    t_pdown.mkdir()
    wr.write_json_atomic(t_pdown / "state.json", {
        "state": "PROVIDER_DOWN", "supervisor_pid": 999, "updated_at": old_iso,
        "attempt": 1, "last_error": {"message": "quota"},
    })
    assert ws.report(tasks_dir, "T06")["state"] == "PROVIDER_DOWN"

    # 6) STALE: dead pid OR stale heartbeat
    t_stale_pid = tasks_dir / "T07"
    t_stale_pid.mkdir()
    wr.write_json_atomic(t_stale_pid / "state.json", {
        "state": "RUNNING", "supervisor_pid": 999, "updated_at": fresh_iso, "attempt": 1,
    })
    assert ws.report(tasks_dir, "T07")["state"] == "STALE"

    t_stale_hb = tasks_dir / "T08"
    t_stale_hb.mkdir()
    wr.write_json_atomic(t_stale_hb / "state.json", {
        "state": "RUNNING", "supervisor_pid": 111, "updated_at": old_iso, "attempt": 1,
    })
    assert ws.report(tasks_dir, "T08")["state"] == "STALE"

    # _print must format all rows cleanly without KeyError
    ws._print([ws.report(tasks_dir, f"T0{i}") for i in range(1, 9)], as_json=False)


def test_worker_status_legacy_and_main_wait_exit_codes(tmp_path: Path, monkeypatch):
    tasks_dir = tmp_path / "tasks"

    # Legacy: no files -> NO RESULT
    (tasks_dir / "L0").mkdir(parents=True)
    assert ws._legacy(tasks_dir / "L0")["state"] == "NO RESULT"

    # Legacy: recent run1.json without verdict -> RUNNING?
    l1 = tasks_dir / "L1"
    l1.mkdir()
    (l1 / "run1.json").write_text("", encoding="utf-8")
    assert ws._legacy(l1)["state"] == "RUNNING?"

    # Legacy: old run1.json with error -> FAILED; run2.json with verdict -> DONE
    l2 = tasks_dir / "L2"
    l2.mkdir()
    r1 = l2 / "run1.json"
    r1.write_text(json.dumps({"sessionID": "s1", "type": "error", "error": {"message": "503"}}) + "\n",
                  encoding="utf-8")
    old_ts = os.path.getmtime(r1) - 500
    os.utime(r1, (old_ts, old_ts))
    assert ws._legacy(l2)["state"] == "FAILED"

    (l2 / "run2.json").write_text(
        json.dumps({"sessionID": "s1", "type": "text",
                    "part": {"text": '{"verdict": "PASS", "status": "completed"}'}}) + "\n",
        encoding="utf-8",
    )
    assert ws._legacy(l2)["state"] == "DONE"

    # main --wait exit codes: 0 (all DONE), 1 (any FAILED/STALE), 3 (timeout)
    wr.write_json_atomic((tasks_dir / "L2" / "state.json"), {"state": "DONE", "attempt": 1})
    assert ws.main(["--tasks-dir", str(tasks_dir), "--wait", "L2"]) == 0

    (tasks_dir / "L3").mkdir()
    wr.write_json_atomic((tasks_dir / "L3" / "state.json"), {"state": "FAILED", "attempt": 1})
    assert ws.main(["--tasks-dir", str(tasks_dir), "--wait", "L2", "L3"]) == 1

    # Timeout -> 3
    (tasks_dir / "L4").mkdir()
    fresh_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    monkeypatch.setattr(ws, "_alive", lambda pid: True)
    wr.write_json_atomic((tasks_dir / "L4" / "state.json"), {
        "state": "RUNNING", "supervisor_pid": 111, "updated_at": fresh_iso, "attempt": 1,
    })
    assert ws.main(["--tasks-dir", str(tasks_dir), "--wait", "--timeout", "0", "L4"]) == 3
