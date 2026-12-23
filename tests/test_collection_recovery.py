import json
import sqlite3
from hashlib import sha256

import pytest

import src.collection_recovery as recovery
from src.collection_ledger import Ledger, LedgerBlocked, initialize


@pytest.fixture
def case(tmp_path):
    job, registry = tmp_path / "job", tmp_path / "registry.json"
    frozen = tmp_path / "input.json"
    frozen.write_text("immutable input")
    plan = {"job_key": "recovery-fixture", "dataset_sha256": "a" * 64,
            "input_pins": [{"path": str(frozen), "sha256": sha256(frozen.read_bytes()).hexdigest()}],
            "runtime_pins": [], "policy": {"max_http": 30, "max_generation_attempts": 10,
            "max_output_tokens": 1000, "max_modeled_cost_usd": 5, "max_aux_http": 3}}
    slots = [{"slot_key": f"q{index}/flash", "id": f"q{index}", "tier": "flash",
              "model": "fixture", "generation_config_sha256": "b" * 64} for index in range(3)]
    initialize(job, plan, slots, registry_path=registry)
    with Ledger(job, registry_path=registry) as ledger:
        done = ledger.begin_attempt(slots[1]["slot_key"], "earlier")
        http = ledger.reserve_http(done, "generation", output_tokens=100, cost_usd=.25)
        ledger.http_result(http, 200)
        ledger.finish_attempt(done, "complete", {**slots[1], "text": "2", "error": None})
        attempt = ledger.begin_attempt(slots[0]["slot_key"], "stopped")
        metadata = ledger.reserve_http(attempt, "metadata")
        ledger.finish_attempt(attempt, "blocked", reason="client_or_transport_error")
        before = ledger.snapshot()
    return dict(job=job, registry=registry, attempt=attempt, metadata=metadata,
                proposal=tmp_path / "proposal.json", before=before, frozen=frozen)


def propose(case):
    return recovery.prepare_recovery(case["job"], case["attempt"], case["proposal"],
                                     registry_path=case["registry"])


def apply(case, result):
    return recovery.apply_recovery(case["job"], case["proposal"], result["sha256"],
                                   registry_path=case["registry"])


def mutate(case, sql, values=()):
    with sqlite3.connect(case["job"] / "ledger.sqlite") as connection:
        connection.execute(sql, values)


def test_explicit_recovery_preserves_history_caps_completed_and_immutable_files(case):
    immutable = {name: (case["job"] / name).read_bytes() for name in ("plan.json", "slots.json")}
    result = propose(case)
    with Ledger(case["job"], registry_path=case["registry"]) as ledger:
        assert ledger.snapshot() == case["before"]
    applied = apply(case, result)
    assert applied["status"] == "APPLIED_PENDING_NO_DISPATCH"
    with Ledger(case["job"], registry_path=case["registry"]) as ledger:
        snapshot = ledger.snapshot()
        assert snapshot["slot_counts"] == {"complete": 1, "pending": 2}
        assert not snapshot["manual_blocked"]
        for key, value in case["before"].items():
            if key not in {"slot_counts", "manual_blocked"}:
                assert snapshot[key] == value
        assert ledger.attempt_records()[-1]["state"] == "blocked"
        assert len(ledger.responses()) == 1
        with pytest.raises(LedgerBlocked, match="chunk_already_stopped"):
            ledger.begin_attempt("q0/flash", "stopped")
        assert ledger.begin_attempt("q0/flash", "next")
    assert all((case["job"] / name).read_bytes() == value for name, value in immutable.items())


def test_idempotency_survives_reopen_without_refund_or_duplicate_event(case):
    result = propose(case)
    event = apply(case, result)["event"]
    assert apply(case, result) == {"status": "ALREADY_APPLIED", "event": event}
    with sqlite3.connect(case["job"] / "ledger.sqlite") as connection:
        assert connection.execute("SELECT COUNT(*) FROM recovery_events").fetchone()[0] == 1


@pytest.mark.parametrize("status", [200, 301, 400, 401, 403, 404, 429, 500])
def test_never_recovers_answered_metadata_auth_model_or_quota_errors(case, status):
    with Ledger(case["job"], registry_path=case["registry"]) as ledger:
        ledger.http_result(case["metadata"], status)
    with pytest.raises(LedgerBlocked, match="zero_post"):
        propose(case)


@pytest.mark.parametrize("state,reason", [("uncertain", "worker_exception"),
    ("complete", "complete"), ("not_sent", "not_sent"), ("blocked", "http_401"),
    ("blocked", "rate_limit_reset_unknown"), ("blocked", "model_mismatch")])
def test_rejects_non_transport_or_non_blocked_attempts(case, state, reason):
    mutate(case, "UPDATE attempts SET state=?,reason=? WHERE attempt_id=?", (state, reason, case["attempt"]))
    with pytest.raises(LedgerBlocked):
        propose(case)


def test_rejects_any_generation_intent_even_without_response(case):
    mutate(case, "INSERT INTO http(attempt_id,kind,output_tokens,cost_usd,created_at) VALUES (?,'generation',1,'0',?)",
           (case["attempt"], "2026-12-07T00:00:00+00:00"))
    with pytest.raises(LedgerBlocked, match="zero_post"):
        propose(case)


def test_proposal_hash_and_code_and_input_pins_are_enforced(case, monkeypatch):
    result = propose(case)
    with pytest.raises(LedgerBlocked, match="proposal_hash"):
        recovery.apply_recovery(case["job"], case["proposal"], "0" * 64, registry_path=case["registry"])
    monkeypatch.setattr(recovery, "_extension_pins", lambda: [])
    with pytest.raises(LedgerBlocked, match="extension_pin"):
        apply(case, result)
    monkeypatch.undo()
    case["frozen"].write_text("changed input")
    with pytest.raises(ValueError):
        apply(case, result)


def test_snapshot_changes_refuse_stale_proposal(case):
    result = propose(case)
    mutate(case, "UPDATE meta SET value=? WHERE key='not_before'", ('"2026-12-08T00:00:00+00:00"',))
    with pytest.raises(LedgerBlocked, match="stale"):
        apply(case, result)


def test_concurrent_ledger_owner_prevents_recovery(case):
    result = propose(case)
    with Ledger(case["job"], registry_path=case["registry"]):
        with pytest.raises(LedgerBlocked, match="locked"):
            apply(case, result)


def test_atomic_rollback_when_slot_update_fails(case):
    result = propose(case)
    mutate(case, """CREATE TRIGGER injected_failure BEFORE UPDATE ON slots
        WHEN NEW.reason='metadata_unsent_reconciled' BEGIN SELECT RAISE(FAIL,'injected'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        apply(case, result)
    with Ledger(case["job"], registry_path=case["registry"]) as ledger:
        assert ledger.snapshot() == case["before"]
        assert not ledger.db.execute("SELECT 1 FROM sqlite_master WHERE name='recovery_events'").fetchone()


def test_rolls_back_trigger_changes_to_history_or_counters(case):
    result = propose(case)
    mutate(case, """CREATE TRIGGER injected_history_change AFTER UPDATE ON slots
        WHEN NEW.reason='metadata_unsent_reconciled' BEGIN UPDATE http SET cost_usd='0.1' WHERE kind='metadata'; END""")
    with pytest.raises(LedgerBlocked, match="history_or_counters"):
        apply(case, result)
    with Ledger(case["job"], registry_path=case["registry"]) as ledger:
        assert ledger.snapshot() == case["before"]


def test_event_tampering_is_not_treated_as_idempotent(case):
    result = propose(case)
    apply(case, result)
    mutate(case, "UPDATE recovery_events SET event_sha256=?", ("0" * 64,))
    with pytest.raises(LedgerBlocked, match="event_hash"):
        apply(case, result)


def test_proposal_is_never_overwritten(case):
    result = propose(case)
    with pytest.raises(FileExistsError):
        propose(case)
    assert sha256(case["proposal"].read_bytes()).hexdigest() == result["sha256"]


@pytest.mark.parametrize("operation", ["prepare", "apply"])
def test_active_attempt_rejection_has_no_implicit_ledger_recovery(case, operation):
    result = propose(case)
    mutate(case, """INSERT INTO attempts(attempt_id,slot_key,tier,chunk_id,state,created_at)
        VALUES ('inflight','q2/flash','flash','other','started','2026-12-07T00:00:00+00:00')""")
    with sqlite3.connect(case["job"] / "ledger.sqlite") as connection:
        before = connection.iterdump()
        before = '\n'.join(before)
    with pytest.raises(LedgerBlocked, match="in_flight"):
        if operation == "prepare":
            recovery.prepare_recovery(case["job"], case["attempt"], case["proposal"].with_name('other.json'),
                                      registry_path=case["registry"])
        else:
            apply(case, result)
    with sqlite3.connect(case["job"] / "ledger.sqlite") as connection:
        assert '\n'.join(connection.iterdump()) == before


@pytest.mark.parametrize("state,status", [("blocked", 401), ("blocked", 404), ("blocked", 429),
                                         ("uncertain", None), ("blocked", None)])
def test_rejects_unsafe_or_unaudited_prior_metadata_history(case, state, status):
    mutate(case, """INSERT INTO attempts(rowid,attempt_id,slot_key,tier,chunk_id,state,reason,created_at)
        VALUES (-1,'prior','q0/flash','flash','prior',?,'client_or_transport_error','2026-12-07T00:00:00+00:00')""", (state,))
    mutate(case, """INSERT INTO http(attempt_id,kind,output_tokens,cost_usd,status_code,created_at)
        VALUES ('prior','metadata',0,'0',?,'2026-12-07T00:00:00+00:00')""", (status,))
    with pytest.raises(LedgerBlocked, match="prior_slot_history"):
        propose(case)


def test_second_explicit_recovery_requires_valid_first_audit(case):
    result = propose(case)
    apply(case, result)
    with Ledger(case["job"], registry_path=case["registry"]) as ledger:
        second = ledger.begin_attempt('q0/flash', 'next')
        ledger.reserve_http(second, 'metadata')
        ledger.finish_attempt(second, 'blocked', reason='client_or_transport_error')
    second_path = case["proposal"].with_name('second.json')
    proposal = recovery.prepare_recovery(case["job"], second, second_path, registry_path=case["registry"])
    recovery.apply_recovery(case["job"], second_path, proposal['sha256'], registry_path=case["registry"])
    with sqlite3.connect(case["job"] / 'ledger.sqlite') as connection:
        assert connection.execute('SELECT COUNT(*) FROM recovery_events').fetchone()[0] == 2


def test_recovery_cannot_change_another_slot_or_requeue_completed_response(case):
    result = propose(case)
    mutate(case, """CREATE TRIGGER injected_other_slot AFTER UPDATE ON slots
        WHEN NEW.reason='metadata_unsent_reconciled' BEGIN UPDATE slots SET status='pending'
        WHERE slot_key='q1/flash'; END""")
    with pytest.raises(LedgerBlocked, match="history_or_counters"):
        apply(case, result)
    with Ledger(case["job"], registry_path=case["registry"]) as ledger:
        assert ledger.snapshot() == case["before"]


def test_hash_and_parse_use_same_bytes_when_proposal_file_changes(case, monkeypatch):
    result = propose(case)
    original_read = type(case['proposal']).read_bytes
    original_bytes = case['proposal'].read_bytes()
    reads = []

    def read_then_replace(path):
        data = original_read(path)
        if path == case['proposal']:
            reads.append(path)
            replacement = json.loads(data)
            replacement['prepared_at'] = '2099-01-01T00:00:00+00:00'
            path.write_text(json.dumps(replacement))
        return data

    monkeypatch.setattr(type(case['proposal']), 'read_bytes', read_then_replace)
    applied = apply(case, result)
    assert len(reads) == 1
    assert applied['event']['proposal'] == json.loads(original_bytes)
    assert applied['event']['proposal_sha256'] == sha256(original_bytes).hexdigest()


def test_runtime_snapshot_isolation_and_fail_closed_pins(tmp_path):
    job, registry = tmp_path / "job", tmp_path / "registry.json"
    frozen = tmp_path / "input.json"
    frozen.write_text("immutable input")
    live_runtime = tmp_path / "runtime_mod.py"
    live_runtime.write_bytes(b"v1-runtime")
    rt_hash = sha256(b"v1-runtime").hexdigest()
    plan = {
        "job_key": "recovery-rt-snapshot",
        "dataset_sha256": "a" * 64,
        "input_pins": [{"path": str(frozen), "sha256": sha256(frozen.read_bytes()).hexdigest()}],
        "runtime_pins": [{"path": str(live_runtime), "sha256": rt_hash}],
        "policy": {
            "max_http": 30,
            "max_generation_attempts": 10,
            "max_output_tokens": 1000,
            "max_modeled_cost_usd": 5,
            "max_aux_http": 3,
        },
    }
    slots = [{"slot_key": "q0/flash", "id": "q0", "tier": "flash", "model": "fixture", "generation_config_sha256": "b" * 64}]
    initialize(job, plan, slots, registry_path=registry)
    snap_runtime = job / "runtime" / "runtime_mod.py"
    assert snap_runtime.is_file()

    with Ledger(job, registry_path=registry) as ledger:
        attempt = ledger.begin_attempt("q0/flash", "stopped")
        ledger.reserve_http(attempt, "metadata")
        ledger.finish_attempt(attempt, "blocked", reason="client_or_transport_error")

    # Live repo file changes, but job runtime snapshot still matches pin -> succeeds.
    live_runtime.write_bytes(b"v2-live-changed")
    prop_path = tmp_path / "proposal.json"
    prop = recovery.prepare_recovery(job, attempt, prop_path, registry_path=registry)
    applied = recovery.apply_recovery(job, prop_path, prop["sha256"], registry_path=registry)
    assert applied["status"] == "APPLIED_PENDING_NO_DISPATCH"

    # Tampering with job runtime snapshot fails closed.
    snap_runtime.write_bytes(b"tampered-snapshot")
    with pytest.raises(ValueError, match="hash drift"):
        recovery.prepare_recovery(job, attempt, tmp_path / "prop2.json", registry_path=registry)

    # Restoring snapshot but tampering with input_pins also fails closed.
    snap_runtime.write_bytes(b"v1-runtime")
    frozen.write_text("tampered input")
    with pytest.raises(ValueError, match="hash drift"):
        recovery.prepare_recovery(job, attempt, tmp_path / "prop3.json", registry_path=registry)
