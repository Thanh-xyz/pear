"""Offline tests for the cascade chunk driver.

No model, no network: everything below mocks collect_one or exercises the pure
helpers. The point is to prove the loop's control flow, which is where the
previous driver had three real bugs.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from contextlib import closing, nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import run_cascade as driver  # noqa: E402
from scripts.cascade_transport import CascadeRateLimited  # noqa: E402


class FakeLedger:
    """Minimal stand-in for the parts of Ledger the loop touches."""

    def __init__(self, plan, slots):
        self.plan = plan
        self._slots = slots

    def pending(self):
        return [{"id": key.split("/")[0]} for key in self._slots if self._slots[key]]

    def snapshot(self):
        return {"slot_counts": {"pending": len(self._slots)}, "manual_blocked": False,
                "not_before": None}


def plan_for(ids):
    return {"ordered_ids": list(ids)}


def test_pending_ids_preserves_plan_order():
    slots = {"b/local": True, "a/local": True, "c/local": True}
    ledger = FakeLedger(plan_for(["c", "a", "b"]), slots)
    assert driver.pending_ids(ledger) == ["c", "a", "b"]


def test_pending_ids_respects_limit():
    slots = {f"{i}/local": True for i in ("a", "b", "c")}
    ledger = FakeLedger(plan_for(["a", "b", "c"]), slots)
    assert driver.pending_ids(ledger, 2) == ["a", "b"]


def test_pending_ids_skips_finished_ids():
    slots = {"a/local": True, "b/local": False}
    ledger = FakeLedger(plan_for(["a", "b"]), slots)
    assert driver.pending_ids(ledger) == ["a"]


class _Cursor:
    @staticmethod
    def fetchone():
        return None


class _DB:
    """Context-manager stand-in for sqlite3.Connection as used by collect_one."""

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def execute(self, *_args, **_kwargs):
        return _Cursor()


class CascadeLedger:
    """Ledger stub that satisfies collect_one's cascade guard."""

    def __init__(self):
        self.plan = {"collection_mode": "cascade"}
        self.finished = []
        self.db = _DB()

    def responses(self):
        return []

    def begin_attempt(self, slot_key, chunk_id):
        return f"attempt:{slot_key}"

    def finish_attempt(self, attempt, outcome, response=None, reason=None, not_before=None):
        self.finished.append(outcome)


def test_cooldown_is_not_a_failure():
    """A rate limit must stop the chunk without raising or counting a failure."""
    def generate(*_args, **_kwargs):
        raise CascadeRateLimited("cascade_http_429")

    result = driver.run_ids(CascadeLedger(), ["a", "b"], "chunk", generate, lambda _r: True)
    assert result == {"stopped": "rate_limit_cooldown", "done": 0}


def test_successful_ids_increment_done():
    result = driver.run_ids(CascadeLedger(), ["a", "b"], "chunk",
                            lambda *_a, **_k: {}, lambda _r: True)
    assert result["done"] == 2
    assert result["stopped"] is None


def test_unknown_review_does_not_count_as_done():
    result = driver.run_ids(CascadeLedger(), ["a"], "chunk",
                            lambda *_a, **_k: {}, lambda _r: None)
    assert result["done"] == 0


def test_seconds_until_future_stamp():
    stamp = (datetime.now(timezone.utc) + timedelta(seconds=90)).isoformat()
    remaining = driver.seconds_until(stamp)
    assert 80 < remaining <= 92


def test_seconds_until_past_or_missing():
    assert driver.seconds_until(None) == 0.0
    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    assert driver.seconds_until(past) == 0.0


def test_seconds_until_malformed_is_zero():
    assert driver.seconds_until("not-a-timestamp") == 0.0


def test_log_appends_without_dropping_history(tmp_path):
    path = tmp_path / "log.json"
    driver.append_log(path, {"chunk": 1})
    driver.append_log(path, {"chunk": 2})
    history = json.loads(path.read_text())
    assert [entry["chunk"] for entry in history] == [1, 2]


def test_log_recovers_from_corrupt_file(tmp_path):
    path = tmp_path / "log.json"
    path.write_text("not json")
    driver.append_log(path, {"chunk": 7})
    assert json.loads(path.read_text()) == [{"chunk": 7}]
    backups = list(tmp_path.glob("log.json.corrupt.*"))
    assert len(backups) == 1
    assert backups[0].read_text() == "not json"


def test_log_backs_up_non_list_json_and_writes_atomically(tmp_path, monkeypatch):
    path = tmp_path / "log.json"
    path.write_text('{"unexpected": true}')
    replace_calls = []
    real_replace = os.replace

    def spy_replace(src, dst):
        replace_calls.append((Path(src), Path(dst)))
        return real_replace(src, dst)

    monkeypatch.setattr(driver.os, "replace", spy_replace)
    driver.append_log(path, {"chunk": 8})
    assert json.loads(path.read_text()) == [{"chunk": 8}]
    backups = list(tmp_path.glob("log.json.corrupt.*"))
    assert len(backups) == 1
    assert backups[0].read_text() == '{"unexpected": true}'
    assert any(dst == path and src.parent == tmp_path for src, dst in replace_calls)
    assert not list(tmp_path.glob(".*.tmp"))


def test_log_atomic_write_preserves_existing_file_on_replace_failure(tmp_path, monkeypatch):
    path = tmp_path / "log.json"
    driver.append_log(path, {"chunk": 1})

    def fail_replace(_src, _dst):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(driver.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated replace failure"):
        driver.append_log(path, {"chunk": 2})
    assert json.loads(path.read_text()) == [{"chunk": 1}]
    assert not list(tmp_path.glob(".*.tmp"))


def test_parser_defaults():
    args = driver.build_parser().parse_args(
        ["--job-dir", "j", "--registry", "r", "--proof", "p", "--proof-sha", "s"])
    assert args.chunk_size == 8
    assert args.count == 1
    assert args.ram_mib == 6144
    assert args.dry_run is False


def test_cooldown_retries_under_a_new_chunk_id():
    """A 429 marks the chunk_id as stopped in the ledger; reusing it blocks forever.

    Regression for the cascade-0003 bug found on 2026-12-15: the driver retried the
    same chunk number after a cooldown and hit LedgerBlocked('chunk_already_stopped').
    """
    import inspect
    source = inspect.getsource(driver.main)
    # The cooldown branch must advance the chunk counter before looping.
    cooldown_branch = source.split('if entry.get("stopped") == "rate_limit_cooldown":')[1]
    head = cooldown_branch.split("continue")[0]
    assert "chunk_no += 1" in head, "cooldown retry must use a new chunk_id"


@pytest.fixture
def job_args(tmp_path):
    plan = dict(plan_for(map(str, range(20))), chunk_max_ids=8, memory_min_available_mib=7000)
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    return ["--job-dir", str(tmp_path), "--registry", "r", "--proof", "p", "--proof-sha", "s",
            "--log", str(tmp_path / "log.json")]


@pytest.fixture
def offline_loop(tmp_path, monkeypatch, job_args):
    plan = json.loads((tmp_path / "plan.json").read_text())
    slots = {f"{i}/local": True for i in plan["ordered_ids"]}
    ledger = FakeLedger(plan, slots)
    monkeypatch.setattr(driver, "Ledger", lambda *a, **kw: nullcontext(ledger))
    monkeypatch.setattr(driver, "read_mem_available_mib", lambda: 9000)
    monkeypatch.setattr(driver.RamGuard, "start", lambda self: self)
    monkeypatch.setattr(driver, "make_generate", Mock())
    monkeypatch.setattr(driver, "make_grade", Mock())
    chunks = []

    def run(_ledger, ids, *_args):
        chunks.append(ids)
        for identifier in ids:
            slots[f"{identifier}/local"] = False
        return {"stopped": None, "done": 0}  # Reviews still consume the ID budget.

    monkeypatch.setattr(driver, "run_ids", run)
    return chunks


@pytest.mark.parametrize("limit,sizes", [(10, [8, 2]), (8, [8]), (0, [])])
def test_ids_limit_across_chunks(job_args, offline_loop, limit, sizes):
    assert driver.main(job_args + ["--count", "2", "--chunk-size", "8", "--ids-limit", str(limit)]) == 0
    assert list(map(len, offline_loop)) == sizes
    assert [i for chunk in offline_loop for i in chunk] == list(map(str, range(limit)))


@pytest.mark.parametrize("size", [-1, 0, 9])
def test_invalid_chunk_size_rejected_before_ledger(job_args, monkeypatch, capsys, size):
    monkeypatch.setattr(driver, "Ledger", Mock(side_effect=AssertionError))
    with pytest.raises(SystemExit) as error:
        driver.main(job_args + ["--chunk-size", str(size)])
    assert error.value.code == 2
    assert "--chunk-size must be between 1 and 8" in capsys.readouterr().err
    driver.Ledger.assert_not_called()


def test_guard_passed_to_transport_and_breach_halts(job_args, offline_loop, monkeypatch):
    guards = []

    def start(guard):
        guards.append(guard)
        return guard

    def blocked(*_args, ram_guard):
        assert ram_guard is guards[0]
        assert ram_guard.threshold_mib == 7000
        ram_guard.breached.set()
        raise driver.LedgerBlocked("cascade_low_ram")

    monkeypatch.setattr(driver.RamGuard, "start", start)
    driver.make_generate.side_effect = blocked
    assert driver.main(job_args + ["--count", "2"]) == 3
    driver.make_generate.assert_called_once()
    assert not offline_loop


def test_dry_run_touches_nothing(tmp_path, job_args, monkeypatch, capsys):
    path = tmp_path / "ledger.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE slots(payload TEXT, status TEXT)")
        db.execute("CREATE TABLE meta(key TEXT, value TEXT)")
        db.execute("INSERT INTO meta VALUES ('not_before', 'null')")
        db.executemany("INSERT INTO slots VALUES (?, 'pending')",
                       [(json.dumps({"id": i}),) for i in ("2", "1", "1")])
        db.execute("INSERT INTO slots VALUES ('{}', 'uncertain')")
    before = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in tmp_path.iterdir()}
    monkeypatch.setattr(driver, "Ledger", Mock(side_effect=AssertionError("would run recovery")))
    connect = sqlite3.connect
    statements = []

    def read_only(database, **kwargs):
        assert database.endswith("?mode=ro&immutable=1") and kwargs["uri"]
        db = connect(database, **kwargs)
        db.set_trace_callback(statements.append)
        return db

    monkeypatch.setattr(sqlite3, "connect", read_only)
    assert driver.main(job_args + ["--dry-run"]) == 0
    driver.Ledger.assert_not_called()
    assert statements and all(sql.startswith("SELECT") for sql in statements)
    assert before == {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in tmp_path.iterdir()}
    result = json.loads(capsys.readouterr().out)
    assert result["sample"] == ["1", "2"]
    assert result["pending_ids"] == 2 and result["total_ids"] == 20
    assert result["slot_counts"] == {"pending": 3, "uncertain": 1}
    assert result["manual_blocked"] is True


def test_cooldown_budget_exhausted_when_transport_already_slept(tmp_path, job_args, monkeypatch):
    """M1: consecutive rate_limit_cooldowns with expired not_before still hit MAX_COOLDOWNS."""
    plan = json.loads((tmp_path / "plan.json").read_text())
    slots = {f"{i}/local": True for i in plan["ordered_ids"]}
    past_stamp = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()

    class PastCooldownLedger(FakeLedger):
        def snapshot(self):
            snap = super().snapshot()
            snap["not_before"] = past_stamp
            return snap

    ledger = PastCooldownLedger(plan, slots)
    monkeypatch.setattr(driver, "MAX_COOLDOWNS", 2)
    monkeypatch.setattr(driver, "Ledger", lambda *a, **kw: nullcontext(ledger))
    monkeypatch.setattr(driver, "read_mem_available_mib", lambda: 9000)
    monkeypatch.setattr(driver.RamGuard, "start", lambda self: self)
    monkeypatch.setattr(driver, "make_generate", Mock())
    monkeypatch.setattr(driver, "make_grade", Mock())
    calls = []

    def rate_limited(_ledger, _ids, chunk_id, *_args):
        calls.append(chunk_id)
        return {"stopped": "rate_limit_cooldown", "done": 0}

    monkeypatch.setattr(driver, "run_ids", rate_limited)
    assert driver.main(job_args + ["--count", "1"]) == 2
    assert calls == ["cascade-0001", "cascade-0002", "cascade-0003"]
    history = json.loads((tmp_path / "log.json").read_text())
    assert history[-1]["reason"] == "cooldown_budget_exhausted"
    assert history[-1]["cooldowns"] == 3
    assert history[-1]["halted_at_chunk"] == 3


def test_cooldown_not_double_counted_when_residual_not_before_remains(tmp_path, job_args, monkeypatch):
    """M1: a single 429 with residual not_before > 0 on next iteration counts once, not twice."""
    plan = json.loads((tmp_path / "plan.json").read_text())
    slots = {f"{i}/local": True for i in plan["ordered_ids"]}
    state = {"not_before": None}

    class ResidualLedger(FakeLedger):
        def snapshot(self):
            snap = super().snapshot()
            snap["not_before"] = state["not_before"]
            return snap

    ledger = ResidualLedger(plan, slots)
    monkeypatch.setattr(driver, "MAX_COOLDOWNS", 1)
    monkeypatch.setattr(driver, "Ledger", lambda *a, **kw: nullcontext(ledger))
    monkeypatch.setattr(driver, "read_mem_available_mib", lambda: 9000)
    monkeypatch.setattr(driver.RamGuard, "start", lambda self: self)
    monkeypatch.setattr(driver, "make_generate", Mock())
    monkeypatch.setattr(driver, "make_grade", Mock())
    sleeps = []
    monkeypatch.setattr(driver.time, "sleep", sleeps.append)
    calls = []

    def run_once(_ledger, ids, chunk_id, *_args):
        calls.append(chunk_id)
        if len(calls) == 1:
            state["not_before"] = (datetime.now(timezone.utc) + timedelta(seconds=10)).isoformat()
            return {"stopped": "rate_limit_cooldown", "done": 0}
        state["not_before"] = None
        for identifier in ids:
            slots[f"{identifier}/local"] = False
        return {"stopped": None, "done": len(ids)}

    monkeypatch.setattr(driver, "run_ids", run_once)
    assert driver.main(job_args + ["--count", "1"]) == 0
    assert calls == ["cascade-0001", "cascade-0002"]
    assert len(sleeps) == 1 and sleeps[0] > 3
    history = json.loads((tmp_path / "log.json").read_text())
    cooldown_entries = [e for e in history if e.get("reason") == "rate_limit_cooldown"]
    assert len(cooldown_entries) == 1
    assert cooldown_entries[0]["cooldowns"] == 1
