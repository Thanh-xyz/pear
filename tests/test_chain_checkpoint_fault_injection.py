"""Failure recovery through the real batch/write loop, with no production clients."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

import pytest

from scripts import run_chains as runner


CONFIGS = ("C0", "C1")
ROWS = [
    {"split": "val", "id": qid, "label": 3, "question": "Tính 40 + 2", "answer": "42"}
    for qid in ("001", "002")
]
KEYS = [(row["split"], row["id"], config) for row in ROWS for config in CONFIGS]


def _no_client(tier):
    pytest.fail("Fault-injection regression must not construct any client")


def _key(record):
    return record["split"], record["id"], record["config"]


@pytest.fixture
def batch(tmp_path, monkeypatch):
    """Keep factory, inputs, fake implementation and execution identity stable on resume."""
    path = tmp_path / "nested" / "chains.jsonl"
    ledger = []

    def fake_run_one(row, config, grader, **options):
        assert options["client_factory"] is _no_client
        ledger.append((row["split"], row["id"], config))
        return {
            "split": row["split"], "id": row["id"], "config": config,
            "label": row["label"], "final_text": "Đáp án: 42",
            "correct": True, "error": None,
        }

    monkeypatch.setattr(runner, "_run_one", fake_run_one)
    monkeypatch.setattr(runner, "_default_client_factory", _no_client)

    def run():
        return runner.run_chains_batch(
            ROWS, CONFIGS, output_jsonl=path, client_factory=_no_client,
            execution_identity={"fixture": "AP220-offline-v1", "transport": "none"},
        )

    return path, ledger, run


class _FaultingAppend:
    """Wrap ONLY one checkpoint append handle; manifest/read handles remain real.

    Flush faults occur after forwarding to the actual stream: a reported failure
    does not imply that bytes are absent. Partial write faults emit a real prefix.
    Context exit closes the real file and does not suppress the injected exception.
    """

    def __init__(self, stream, path, mode, at, error):
        self.stream, self.path = stream, path
        self.mode, self.at, self.error = mode, at, error
        self.writes = self.flushes = 0
        self.flushed_bytes = []
        self.partial_bytes = None

    def __enter__(self):
        self.stream.__enter__()
        return self

    def __exit__(self, *exc):
        return self.stream.__exit__(*exc)

    def write(self, text):
        self.writes += 1
        if self.writes == self.at:
            if self.mode == "write":
                raise self.error
            if self.mode == "partial":
                # Cut before the closing quote/object/newline, not a handcrafted
                # checkpoint fixture: this text is produced by the real runner.
                prefix = text[:max(1, len(text) // 2)]
                self.stream.write(prefix)
                self.stream.flush()
                self.partial_bytes = prefix.encode("utf-8")
                raise self.error
        return self.stream.write(text)

    def flush(self):
        self.flushes += 1
        self.stream.flush()
        self.flushed_bytes.append(self.path.read_bytes())
        if self.mode in ("flush", "interrupt") and self.flushes == self.at:
            raise self.error


def _inject(monkeypatch, path, mode, at, error):
    original_open = Path.open
    handles = []

    def patched_open(candidate, *args, **kwargs):
        stream = original_open(candidate, *args, **kwargs)
        open_mode = args[0] if args else kwargs.get("mode", "r")
        if candidate == path and open_mode == "a":
            wrapper = _FaultingAppend(stream, path, mode, at, error)
            handles.append(wrapper)
            return wrapper
        return stream

    monkeypatch.setattr(Path, "open", patched_open)
    return handles


def _sidecar(path):
    return path.with_name(path.name + ".manifest.json")


def _assert_complete(path, run, before, manifest_before):
    records = run()
    assert [_key(record) for record in records] == KEYS
    assert [_key(json.loads(line)) for line in path.read_bytes().splitlines()] == KEYS
    assert all(record["correct"] is True and record["error"] is None for record in records)
    assert path.read_bytes().startswith(before)
    assert _sidecar(path).read_bytes() == manifest_before
    final_bytes = path.read_bytes()
    assert run() == records
    assert path.read_bytes() == final_bytes
    return records


def test_interrupt_after_first_flush_resumes_without_reexecuting_saved_pair(batch, monkeypatch):
    path, ledger, run = batch
    interruption = KeyboardInterrupt("AP220: interruption after first actual flush")
    with monkeypatch.context() as fault:
        handles = _inject(fault, path, "interrupt", 1, interruption)
        with pytest.raises(KeyboardInterrupt) as raised:
            run()
        assert raised.value is interruption
    handle, = handles
    before = path.read_bytes()
    manifest_before = _sidecar(path).read_bytes()
    assert handle.stream.closed
    assert handle.writes == handle.flushes == 1
    assert handle.flushed_bytes == [before]
    assert before.endswith(b"\n")
    assert [_key(json.loads(line)) for line in before.splitlines()] == KEYS[:1]
    assert ledger == KEYS[:1]  # No second pair executed before interruption.

    _assert_complete(path, run, before, manifest_before)
    assert ledger == KEYS
    assert Counter(ledger) == Counter(KEYS)


@pytest.mark.parametrize("mode,at", [("write", 1), ("write", 2), ("flush", 1), ("flush", 2)])
def test_io_error_propagates_and_resume_reconciles_actual_written_pairs(batch, monkeypatch, mode, at):
    path, ledger, run = batch
    error = OSError(f"AP220: injected {mode} failure on pair {at}")
    with monkeypatch.context() as fault:
        handles = _inject(fault, path, mode, at, error)
        with pytest.raises(OSError) as raised:
            run()
        assert raised.value is error  # Not returned as a successful batch/error record.
    handle, = handles
    before = path.read_bytes()
    manifest_before = _sidecar(path).read_bytes()
    saved_count = at - 1 if mode == "write" else at
    saved_keys = [_key(json.loads(line)) for line in before.splitlines()]
    assert handle.stream.closed
    assert saved_keys == KEYS[:saved_count]
    assert ledger == KEYS[:at]
    if saved_count:
        assert handle.flushed_bytes[-1] == before
    else:
        assert before == b""

    _assert_complete(path, run, before, manifest_before)
    expected_ledger = KEYS[:at] + KEYS[saved_count:]
    assert ledger == expected_ledger
    counts = Counter(ledger)
    assert all(counts[key] == 1 for key in saved_keys)
    if mode == "write":
        assert counts[KEYS[at - 1]] == 2  # Generated but unwritten pair must run again.


def test_partial_write_tail_is_rejected_before_any_resume_generation(batch, monkeypatch):
    path, ledger, run = batch
    error = OSError("AP220: second record write cut short")
    with monkeypatch.context() as fault:
        handles = _inject(fault, path, "partial", 2, error)
        with pytest.raises(OSError) as raised:
            run()
        assert raised.value is error
    handle, = handles
    before = path.read_bytes()
    manifest_before = _sidecar(path).read_bytes()
    flushed_first, = handle.flushed_bytes
    assert handle.stream.closed
    assert _key(json.loads(flushed_first)) == KEYS[0]
    assert handle.partial_bytes
    assert before == flushed_first + handle.partial_bytes
    assert not before.endswith(b"\n")
    with pytest.raises(json.JSONDecodeError):
        json.loads(handle.partial_bytes)
    assert ledger == KEYS[:2]
    calls_before = ledger.copy()

    # Repeat refusal to rule out an automatic repair/truncation on the first try.
    for _ in range(2):
        with pytest.raises(ValueError, match="Invalid JSON at checkpoint line 2"):
            run()
        assert ledger == calls_before
        assert path.read_bytes() == before
        assert _sidecar(path).read_bytes() == manifest_before
