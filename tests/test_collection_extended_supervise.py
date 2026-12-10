"""Regression tests for supervise() worker_reaped verification in src/collection_extended.py."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from src import collection_extended as mod


class _FakeLedger:
    def __init__(self, _job: Path) -> None:
        pass

    def __enter__(self) -> "_FakeLedger":
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def snapshot(self) -> dict[str, int]:
        return {"http": 0, "complete": 0}


class _FakeProcess:
    def __init__(
        self,
        *,
        poll_sequence: list[int | None | Exception],
        reap_exit_code: int | None = -15,
    ) -> None:
        self._polls = list(poll_sequence)
        self._reap_exit_code = reap_exit_code
        self.returncode: int | None = None
        self.waited = False

    def poll(self) -> int | None:
        if self._polls:
            val = self._polls.pop(0)
            if isinstance(val, Exception):
                raise val
            self.returncode = val
            return val
        return self.returncode

    def wait(self) -> int | None:
        self.waited = True
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


class TestSuperviseWorkerReaped(unittest.TestCase):
    def _run_supervise(self, fake_proc: _FakeProcess, *, reap_sets_exit: bool = True):
        reap_calls: list[_FakeProcess] = []

        def fake_terminate_and_reap(proc: _FakeProcess) -> None:
            reap_calls.append(proc)
            if reap_sets_exit:
                proc.returncode = proc._reap_exit_code

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / "job"
            free = root / "free.json"
            proof = root / "proof.json"
            free.write_text("{}", encoding="utf-8")
            proof.write_text("{}", encoding="utf-8")

            with (
                mock.patch.object(mod, "verify_operational", return_value=None),
                mock.patch.object(mod, "memory_available_mib", return_value=8192.0),
                mock.patch.object(mod.subprocess, "Popen", return_value=fake_proc),
                mock.patch("src.next_run_launcher.terminate_and_reap", side_effect=fake_terminate_and_reap),
                mock.patch("src.collection_ledger.Ledger", _FakeLedger),
            ):
                result = mod.supervise(job, free, "free_sha", proof, "proof_sha", max_ids=1, deadline=10)
            saved = json.loads((job / "sessions" / result["session"] / "supervisor.json").read_text(encoding="utf-8"))
            return result, saved, reap_calls

    def test_normal_exit_marks_worker_reaped_true_without_terminate(self) -> None:
        proc = _FakeProcess(poll_sequence=[0, 0, 0])
        result, saved, reap_calls = self._run_supervise(proc)
        self.assertEqual(reap_calls, [])
        self.assertTrue(proc.waited)
        self.assertTrue(result["worker_reaped"])
        self.assertTrue(saved["worker_reaped"])
        self.assertIsNone(result["stop_reason"])

    def test_ram_limit_triggers_terminate_and_reap_and_verifies_exit(self) -> None:
        # First poll None -> RAM check triggers break -> finally polls None -> terminate_and_reap sets -15 -> final poll -15
        proc = _FakeProcess(poll_sequence=[None, None], reap_exit_code=-15)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / "job"
            free = root / "free.json"
            proof = root / "proof.json"
            free.write_text("{}", encoding="utf-8")
            proof.write_text("{}", encoding="utf-8")
            reap_calls: list[_FakeProcess] = []

            def fake_reap(p: _FakeProcess) -> None:
                reap_calls.append(p)
                p.returncode = -15

            with (
                mock.patch.object(mod, "verify_operational", return_value=None),
                mock.patch.object(mod, "memory_available_mib", return_value=1024.0),
                mock.patch.object(mod.subprocess, "Popen", return_value=proc),
                mock.patch("src.next_run_launcher.terminate_and_reap", side_effect=fake_reap),
                mock.patch("src.collection_ledger.Ledger", _FakeLedger),
            ):
                result = mod.supervise(job, free, "free_sha", proof, "proof_sha", max_ids=1, deadline=10)
            self.assertEqual(len(reap_calls), 1)
            self.assertEqual(result["stop_reason"], "supervisor_deadline_or_ram")
            self.assertTrue(result["worker_reaped"])
            self.assertEqual(result["returncode"], -15)

    def test_unreaped_process_reports_worker_reaped_false(self) -> None:
        # Even after terminate_and_reap, process.poll() remains None -> must NOT claim worker_reaped=True
        proc = _FakeProcess(poll_sequence=[None, None, None], reap_exit_code=None)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / "job"
            free = root / "free.json"
            proof = root / "proof.json"
            free.write_text("{}", encoding="utf-8")
            proof.write_text("{}", encoding="utf-8")
            reap_calls: list[_FakeProcess] = []

            def noop_reap(p: _FakeProcess) -> None:
                reap_calls.append(p)

            with (
                mock.patch.object(mod, "verify_operational", return_value=None),
                mock.patch.object(mod, "memory_available_mib", return_value=1024.0),
                mock.patch.object(mod.subprocess, "Popen", return_value=proc),
                mock.patch("src.next_run_launcher.terminate_and_reap", side_effect=noop_reap),
                mock.patch("src.collection_ledger.Ledger", _FakeLedger),
            ):
                result = mod.supervise(job, free, "free_sha", proof, "proof_sha", max_ids=1, deadline=10)
            self.assertEqual(len(reap_calls), 1)
            self.assertFalse(result["worker_reaped"])

    def test_poll_exception_in_finally_still_calls_terminate_and_reap(self) -> None:
        proc = _FakeProcess(poll_sequence=[RuntimeError("poll failed"), RuntimeError("poll failed again")], reap_exit_code=-9)
        reap_calls: list[_FakeProcess] = []

        def fake_reap(p: _FakeProcess) -> None:
            reap_calls.append(p)
            p.returncode = -9

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = root / "job"
            free = root / "free.json"
            proof = root / "proof.json"
            free.write_text("{}", encoding="utf-8")
            proof.write_text("{}", encoding="utf-8")

            with (
                mock.patch.object(mod, "verify_operational", return_value=None),
                mock.patch.object(mod, "memory_available_mib", return_value=8192.0),
                mock.patch.object(mod.subprocess, "Popen", return_value=proc),
                mock.patch("src.next_run_launcher.terminate_and_reap", side_effect=fake_reap),
                mock.patch("src.collection_ledger.Ledger", _FakeLedger),
            ):
                with self.assertRaises(RuntimeError):
                    mod.supervise(job, free, "free_sha", proof, "proof_sha", max_ids=1, deadline=10)
            self.assertEqual(len(reap_calls), 1)

    def test_post_reap_poll_exception_records_worker_reaped_false(self) -> None:
        # Normal exit (poll 0 in while, poll 0 in finally) followed by poll raising on verification
        proc = _FakeProcess(poll_sequence=[0, 0, RuntimeError("post-wait poll failed")])
        result, saved, reap_calls = self._run_supervise(proc)
        self.assertEqual(reap_calls, [])
        self.assertTrue(proc.waited)
        self.assertFalse(result["worker_reaped"])
        self.assertFalse(saved["worker_reaped"])

    def test_real_terminate_and_reap_handles_poll_exception(self) -> None:
        from src.next_run_launcher import terminate_and_reap

        class _BrokenPollProc:
            def __init__(self) -> None:
                self.terminated = False
                self.waited = False

            def poll(self):
                raise RuntimeError("poll broken")

            def terminate(self) -> None:
                self.terminated = True

            def wait(self, timeout=None) -> int:
                self.waited = True
                return -15

        proc = _BrokenPollProc()
        mod._safe_terminate_and_reap(proc, terminate_and_reap, grace_seconds=1)
        self.assertTrue(proc.terminated)
        self.assertTrue(proc.waited)


if __name__ == "__main__":
    unittest.main()
