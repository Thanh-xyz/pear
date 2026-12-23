"""Explicit, hash-bound defer-only disposition for one uncertain cloud generation POST.

When a cloud generation POST fails with a transport error (``status_code=None``,
``headers=None``), whether the provider processed or counted the request cannot
be proven. Therefore this extension NEVER requeues the slot to ``pending``, NEVER
refunds reservations, and NEVER invents a response. Instead it transitions the
single uncertain slot to ``deferred_cloud_uncertain_transport`` with an immutable
audit record so the question remains ``unknown`` and remaining pending slots can
continue cleanly.
"""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from src.collection_ledger import (
    DEFAULT_REGISTRY,
    ROOT,
    LedgerBlocked,
    _digest,
    _dumps,
    _fsync_dir,
    _loads,
    _write_new,
)
from src.collection_recovery import RecoveryLedger, TABLES, _history
from src.resumable_collection import verify_job_pins, verify_pins

SCHEMA = "collection-cloud-uncertain-defer-v1"
DEFERRED_STATUS = "deferred_cloud_uncertain_transport"
DEFERRED_REASON = "cloud_generation_transport_uncertain_deferred"
# Single-slot collection and the cascade driver record the same failure differently.
TRANSPORT_REASONS = ("client_or_transport_error", "cascade_error")


def _file_hash(path: str | Path) -> str:
    return sha256(Path(path).read_bytes()).hexdigest()


def extension_pins() -> list[dict[str, str]]:
    return [
        {"path": str(ROOT / rel), "sha256": _file_hash(ROOT / rel)}
        for rel in ("src/collection_cloud_defer.py", "scripts/defer_cloud_uncertain.py")
    ]


def _existing(ledger: RecoveryLedger, attempt_id: str) -> dict | None:
    if not ledger.db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='cloud_defer_events' AND type='table'"
    ).fetchone():
        return None
    row = ledger.db.execute(
        "SELECT * FROM cloud_defer_events WHERE attempt_id=?", (attempt_id,)
    ).fetchone()
    if row is None:
        return None
    event = _loads(row["event"])
    if _digest(event) != row["event_sha256"] or event["proposal_sha256"] != row["proposal_sha256"]:
        raise LedgerBlocked("cloud_defer_event_hash_drift")
    return event


def _evidence(ledger: RecoveryLedger, attempt_id: str) -> dict:
    verify_job_pins(ledger.plan, ledger.job_dir)
    if ledger.db.execute("SELECT 1 FROM attempts WHERE state='started'").fetchone():
        raise LedgerBlocked("cloud_defer_attempt_in_flight")
    attempt = ledger.db.execute(
        "SELECT * FROM attempts WHERE attempt_id=?", (attempt_id,)
    ).fetchone()
    if (
        attempt is None
        or attempt["state"] != "uncertain"
        or attempt["tier"] not in {"flash", "pro"}
        or attempt["reason"] not in TRANSPORT_REASONS
        or attempt["response"] is not None
        or attempt["response_sha256"] is not None
    ):
        raise LedgerBlocked("cloud_defer_requires_uncertain_cloud_transport")

    slot = ledger.db.execute(
        "SELECT * FROM slots WHERE slot_key=?", (attempt["slot_key"],)
    ).fetchone()
    latest = ledger.db.execute(
        "SELECT attempt_id FROM attempts WHERE slot_key=? ORDER BY rowid DESC LIMIT 1",
        (attempt["slot_key"],),
    ).fetchone()
    if (
        slot is None
        or slot["status"] != "uncertain"
        or slot["reason"] != attempt["reason"]
        or latest is None
        or latest[0] != attempt_id
    ):
        raise LedgerBlocked("cloud_defer_slot_or_latest_attempt_mismatch")

    responded = ledger.db.execute(
        "SELECT 1 FROM attempts WHERE slot_key=? AND response IS NOT NULL",
        (attempt["slot_key"],),
    ).fetchone()
    if responded:
        raise LedgerBlocked("cloud_defer_slot_already_has_response")

    http_rows = [
        dict(r)
        for r in ledger.db.execute(
            "SELECT * FROM http WHERE attempt_id=? ORDER BY http_id", (attempt_id,)
        )
    ]
    gen_rows = [r for r in http_rows if r["kind"] == "generation"]
    if (
        len(gen_rows) != 1
        or gen_rows[0]["status_code"] is not None
        or gen_rows[0]["headers"] not in (None, "{}")
        or (ledger.job_dir / "transport" / f"{gen_rows[0]['http_id']}.json").exists()
    ):
        raise LedgerBlocked("cloud_defer_requires_unanswered_generation_post")

    expected_slots = [dict(r) for r in ledger.db.execute("SELECT * FROM slots ORDER BY rowid")]
    for expected in expected_slots:
        if expected["slot_key"] == attempt["slot_key"]:
            expected.update(status=DEFERRED_STATUS, reason=DEFERRED_REASON)

    return {
        "mode": "defer_cloud_uncertain_transport",
        "job": str(ledger.job_dir),
        "plan_sha256": _file_hash(ledger.job_dir / "plan.json"),
        "slots_sha256": _file_hash(ledger.job_dir / "slots.json"),
        "attempt": dict(attempt),
        "slot": {key: slot[key] for key in ("slot_key", "status", "reason")},
        "http": http_rows,
        "snapshot": ledger.snapshot(),
        "history": _history(ledger),
        "expected_slots_after": _digest(expected_slots),
        "extension_pins": extension_pins(),
        "pin_policy": "append-only defer-only cloud extension; original runtime/input/plan unchanged",
    }


def propose_defer(
    job_dir: str | Path,
    attempt_id: str,
    output: str | Path,
    *,
    registry_path: Path = DEFAULT_REGISTRY,
) -> dict:
    with RecoveryLedger(job_dir, registry_path=registry_path) as ledger:
        proposal = {
            "schema_version": SCHEMA,
            "actor": "assistant_session",
            "prepared_at": ledger._time().isoformat(),
            "evidence": _evidence(ledger, attempt_id),
        }
        output_path = Path(output).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        _write_new(output_path, proposal)
        _fsync_dir(output_path.parent)
    return {
        "status": "PROPOSED_NOT_APPLIED",
        "proposal": str(output_path),
        "sha256": _file_hash(output_path),
        "slot_requeued": False,
        "reservations_refunded": False,
    }


def apply_defer(
    job_dir: str | Path,
    proposal_path: str | Path,
    expected_sha256: str,
    *,
    registry_path: Path = DEFAULT_REGISTRY,
) -> dict:
    prop_path = Path(proposal_path).resolve()
    raw = prop_path.read_bytes()
    if sha256(raw).hexdigest() != expected_sha256:
        raise LedgerBlocked("cloud_defer_proposal_hash_drift")
    proposal = _loads(raw.decode("utf-8"))
    if (
        set(proposal) != {"schema_version", "actor", "prepared_at", "evidence"}
        or proposal["schema_version"] != SCHEMA
        or proposal["actor"] != "assistant_session"
    ):
        raise LedgerBlocked("cloud_defer_invalid_proposal")
    evidence = proposal["evidence"]
    verify_pins(evidence["extension_pins"])
    if evidence["extension_pins"] != extension_pins():
        raise LedgerBlocked("cloud_defer_extension_pin_drift")

    attempt_id = evidence["attempt"]["attempt_id"]
    with RecoveryLedger(job_dir, registry_path=registry_path) as ledger:
        verify_job_pins(ledger.plan, ledger.job_dir)
        existing = _existing(ledger, attempt_id)
        if existing is not None:
            if existing["proposal_sha256"] != expected_sha256:
                raise LedgerBlocked("cloud_defer_already_applied_with_another_proposal")
            return {"status": "ALREADY_APPLIED", "event": existing}
        if evidence != _evidence(ledger, attempt_id):
            raise LedgerBlocked("cloud_defer_stale_or_changed_evidence")

        try:
            ledger.db.execute("BEGIN IMMEDIATE")
            ledger.db.execute(
                """CREATE TABLE IF NOT EXISTS cloud_defer_events
                (attempt_id TEXT PRIMARY KEY, proposal_sha256 TEXT NOT NULL,
                 event TEXT NOT NULL, event_sha256 TEXT NOT NULL)"""
            )
            updated = ledger.db.execute(
                """UPDATE slots SET status=?, reason=?
                WHERE slot_key=? AND status='uncertain' AND reason=?""",
                (DEFERRED_STATUS, DEFERRED_REASON, evidence["attempt"]["slot_key"],
                 evidence["attempt"]["reason"]),
            )
            if updated.rowcount != 1:
                raise LedgerBlocked("cloud_defer_slot_changed")
            after = ledger.snapshot()
            history = _history(ledger)
            if (
                any(history[table] != evidence["history"][table] for table in TABLES if table != "slots")
                or history["slots"] != evidence["expected_slots_after"]
                or any(
                    after[key] != value
                    for key, value in evidence["snapshot"].items()
                    if key not in {"slot_counts", "manual_blocked"}
                )
            ):
                raise LedgerBlocked("cloud_defer_history_or_counters_changed")
            event = {
                "schema_version": SCHEMA,
                "proposal_sha256": expected_sha256,
                "proposal": proposal,
                "applied_at": ledger._time().isoformat(),
                "snapshot_after": after,
                "history_after": history,
                "old_attempt_preserved": True,
                "reservations_refunded": False,
                "slot_requeued": False,
            }
            ledger.db.execute(
                "INSERT INTO cloud_defer_events VALUES (?,?,?,?)",
                (attempt_id, expected_sha256, _dumps(event), _digest(event)),
            )
            if _history(ledger) != history or _existing(ledger, attempt_id) != event:
                raise LedgerBlocked("cloud_defer_audit_commit_changed_history")
            ledger.db.commit()
        except BaseException:
            ledger.db.rollback()
            raise
        return {"status": "APPLIED_DEFERRED_NO_REQUEUE", "event": event}
