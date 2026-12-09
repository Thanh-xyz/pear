"""Explicit, audited recovery of one metadata-only failure; never dispatches."""
from hashlib import sha256
from pathlib import Path

from src.collection_ledger import (DEFAULT_REGISTRY, ROOT, Ledger, LedgerBlocked,
                                   _digest, _dumps, _fsync_dir, _loads, _write_new)
from src.resumable_collection import verify_pins

SCHEMA = "collection-unsent-recovery-v1"
TABLES = ("attempts", "http", "meta", "slots", "stopped_chunks")


class RecoveryLedger(Ledger):
    def _recover(self):
        if self.db.execute("SELECT 1 FROM attempts WHERE state='started'").fetchone():
            raise LedgerBlocked("recovery_attempt_in_flight")


def _file_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def _extension_pins():
    return [{"path": str(ROOT / name), "sha256": _file_hash(ROOT / name)}
            for name in ("src/collection_recovery.py", "scripts/recover_collection.py")]


def _history(ledger):
    return {table: _digest([dict(row) for row in ledger.db.execute(
        "SELECT * FROM " + table + " ORDER BY rowid")]) for table in TABLES}


def _metadata_only(rows):
    return (len(rows) == 1 and rows[0]["kind"] == "metadata"
            and rows[0]["status_code"] is None and rows[0]["output_tokens"] == 0
            and str(rows[0]["cost_usd"]) in {"0", "0.0"} and rows[0]["headers"] in (None, "{}"))


def _evidence(ledger, attempt_id):
    verify_pins(ledger.plan["input_pins"] + ledger.plan["runtime_pins"])
    if ledger.db.execute("SELECT 1 FROM attempts WHERE state='started'").fetchone():
        raise LedgerBlocked("recovery_attempt_in_flight")
    attempt = ledger.db.execute("SELECT * FROM attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
    if (attempt is None or attempt["state"] != "blocked"
            or attempt["reason"] != "client_or_transport_error"
            or attempt["tier"] not in {"flash", "pro"}
            or attempt["response"] is not None or attempt["response_sha256"] is not None):
        raise LedgerBlocked("recovery_requires_blocked_metadata_transport")
    slot = ledger.db.execute("SELECT * FROM slots WHERE slot_key=?", (attempt["slot_key"],)).fetchone()
    latest = ledger.db.execute("SELECT attempt_id FROM attempts WHERE slot_key=? ORDER BY rowid DESC LIMIT 1",
                               (attempt["slot_key"],)).fetchone()
    if (slot is None or slot["status"] != "blocked" or slot["reason"] != attempt["reason"]
            or latest[0] != attempt_id):
        raise LedgerBlocked("recovery_slot_or_latest_attempt_mismatch")
    posted = ledger.db.execute("""SELECT 1 FROM http h JOIN attempts a ON h.attempt_id=a.attempt_id
        WHERE a.slot_key=? AND h.kind='generation'""", (attempt["slot_key"],)).fetchone()
    responded = ledger.db.execute("SELECT 1 FROM attempts WHERE slot_key=? AND response IS NOT NULL",
                                  (attempt["slot_key"],)).fetchone()
    rows = [dict(row) for row in ledger.db.execute(
        "SELECT * FROM http WHERE attempt_id=? ORDER BY http_id", (attempt_id,))]
    if posted or responded or not _metadata_only(rows):
        raise LedgerBlocked("recovery_requires_zero_post_unanswered_metadata")
    for prior in ledger.db.execute("SELECT * FROM attempts WHERE slot_key=? AND attempt_id!=?",
                                   (attempt["slot_key"], attempt_id)).fetchall():
        prior_http = [dict(row) for row in ledger.db.execute(
            "SELECT * FROM http WHERE attempt_id=? ORDER BY http_id", (prior["attempt_id"],))]
        if (prior["state"] != "blocked" or prior["reason"] != "client_or_transport_error"
                or prior["response"] is not None or prior["response_sha256"] is not None
                or not _metadata_only(prior_http) or _existing(ledger, prior["attempt_id"]) is None):
            raise LedgerBlocked("recovery_unsafe_or_unaudited_prior_slot_history")
    expected_slots = [dict(row) for row in ledger.db.execute("SELECT * FROM slots ORDER BY rowid")]
    for expected in expected_slots:
        if expected["slot_key"] == attempt["slot_key"]:
            expected.update(status="pending", reason="metadata_unsent_reconciled")
    return {"job": str(ledger.job_dir), "plan_sha256": _file_hash(ledger.job_dir / "plan.json"),
            "slots_sha256": _file_hash(ledger.job_dir / "slots.json"),
            "attempt": dict(attempt), "slot": {key: slot[key] for key in ("slot_key", "status", "reason")},
            "metadata": rows, "snapshot": ledger.snapshot(), "history": _history(ledger),
            "expected_slots_after": _digest(expected_slots),
            "extension_pins": _extension_pins(),
            "pin_policy": "append-only recovery extension; original runtime/input/plan unchanged"}


def prepare_recovery(job_dir, attempt_id, output, *, registry_path=DEFAULT_REGISTRY):
    with RecoveryLedger(job_dir, registry_path=registry_path) as ledger:
        proposal = {"schema_version": SCHEMA, "actor": "assistant_session",
                    "prepared_at": ledger._time().isoformat(), "evidence": _evidence(ledger, attempt_id)}
        output = Path(output).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        _write_new(output, proposal)
        _fsync_dir(output.parent)
    return {"status": "PROPOSED_NOT_APPLIED", "proposal": str(output),
            "sha256": _file_hash(output), "generation_post": 0}


def _existing(ledger, attempt_id):
    if not ledger.db.execute("SELECT 1 FROM sqlite_master WHERE name='recovery_events' AND type='table'").fetchone():
        return None
    row = ledger.db.execute("SELECT * FROM recovery_events WHERE attempt_id=?", (attempt_id,)).fetchone()
    if row is None:
        return None
    event = _loads(row["event"])
    if _digest(event) != row["event_sha256"] or event["proposal_sha256"] != row["proposal_sha256"]:
        raise LedgerBlocked("recovery_event_hash_drift")
    return event


def apply_recovery(job_dir, proposal_path, expected_sha256, *, registry_path=DEFAULT_REGISTRY):
    proposal_path = Path(proposal_path).resolve()
    proposal_bytes = proposal_path.read_bytes()
    if sha256(proposal_bytes).hexdigest() != expected_sha256:
        raise LedgerBlocked("recovery_proposal_hash_drift")
    proposal = _loads(proposal_bytes.decode("utf-8"))
    if (set(proposal) != {"schema_version", "actor", "prepared_at", "evidence"}
            or proposal["schema_version"] != SCHEMA or proposal["actor"] != "assistant_session"):
        raise LedgerBlocked("recovery_invalid_proposal")
    evidence = proposal["evidence"]
    verify_pins(evidence["extension_pins"])
    if evidence["extension_pins"] != _extension_pins():
        raise LedgerBlocked("recovery_extension_pin_drift")
    attempt_id = evidence["attempt"]["attempt_id"]
    with RecoveryLedger(job_dir, registry_path=registry_path) as ledger:
        verify_pins(ledger.plan["input_pins"] + ledger.plan["runtime_pins"])
        existing = _existing(ledger, attempt_id)
        if existing is not None:
            if existing["proposal_sha256"] != expected_sha256:
                raise LedgerBlocked("recovery_already_applied_with_another_proposal")
            return {"status": "ALREADY_APPLIED", "event": existing}
        if evidence != _evidence(ledger, attempt_id):
            raise LedgerBlocked("recovery_stale_or_changed_evidence")
        try:
            ledger.db.execute("BEGIN IMMEDIATE")
            ledger.db.execute("""CREATE TABLE IF NOT EXISTS recovery_events
                (attempt_id TEXT PRIMARY KEY, proposal_sha256 TEXT NOT NULL,
                 event TEXT NOT NULL, event_sha256 TEXT NOT NULL)""")
            updated = ledger.db.execute("""UPDATE slots SET status='pending',reason='metadata_unsent_reconciled'
                WHERE slot_key=? AND status='blocked' AND reason='client_or_transport_error'""",
                (evidence["attempt"]["slot_key"],))
            if updated.rowcount != 1:
                raise LedgerBlocked("recovery_slot_changed")
            after = ledger.snapshot()
            history = _history(ledger)
            if (any(history[table] != evidence["history"][table] for table in TABLES if table != "slots")
                    or history["slots"] != evidence["expected_slots_after"]
                    or any(after[key] != value for key, value in evidence["snapshot"].items()
                           if key not in {"slot_counts", "manual_blocked"})):
                raise LedgerBlocked("recovery_history_or_counters_changed")
            event = {"schema_version": SCHEMA, "proposal_sha256": expected_sha256,
                     "proposal": proposal, "applied_at": ledger._time().isoformat(),
                     "snapshot_after": after, "history_after": history,
                     "old_attempt_preserved": True, "reservations_refunded": False}
            ledger.db.execute("INSERT INTO recovery_events VALUES (?,?,?,?)",
                              (attempt_id, expected_sha256, _dumps(event), _digest(event)))
            if _history(ledger) != history or _existing(ledger, attempt_id) != event:
                raise LedgerBlocked("recovery_audit_commit_changed_history")
            ledger.db.commit()
        except BaseException:
            ledger.db.rollback()
            raise
        return {"status": "APPLIED_PENDING_NO_DISPATCH", "event": event}
