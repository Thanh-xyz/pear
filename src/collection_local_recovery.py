"""Explicit recovery after a uniquely correlated, server-cancelled local POST.

No response is invented and no reservation is refunded. Journald is read again
at apply time. Cloud, successful, still running and ambiguous requests refuse.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess

from src.collection_ledger import DEFAULT_REGISTRY, ROOT, LedgerBlocked, _digest, _dumps, _loads, _write_new
from src.collection_recovery import RecoveryLedger, TABLES, _history
from src.resumable_collection import verify_pins

SCHEMA = "collection-local-cancel-recovery-v1"
JOURNAL_KEYS = ("__CURSOR", "__REALTIME_TIMESTAMP", "__MONOTONIC_TIMESTAMP", "_BOOT_ID", "_PID", "MESSAGE", "_SYSTEMD_USER_UNIT")


def extension_pins():
    return [{"path": str(ROOT / p), "sha256": sha256((ROOT / p).read_bytes()).hexdigest()}
            for p in ("src/collection_local_recovery.py", "src/collection_extended.py", "scripts/collect_labels_extended.py")]


def read_journal(start, end):
    # systemd on the local host rejects ISO8601 timezone offsets. Preserve UTC
    # microseconds while rendering its documented timestamp format.
    start, end = (datetime.fromisoformat(s).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f UTC")
                  for s in (start, end))
    result = subprocess.run(["journalctl", "--user", "-u", "ollama.service", "--since", start,
                             "--until", end, "-o", "json", "--no-pager"],
                            capture_output=True, text=True, check=True, timeout=15)
    return [{k: r[k] for k in JOURNAL_KEYS if k in r}
            for r in (json.loads(line) for line in result.stdout.splitlines() if line.strip())]


def validate_cancel(rows, created_at, *, reason="client_or_transport_error"):
    start = datetime.fromisoformat(created_at).timestamp()
    if reason == "crash_after_generation_intent":
        boots = {r.get("_BOOT_ID") for r in rows}
        if len(boots) != 1:
            raise LedgerBlocked("cancel_journal_identity_ambiguous")
        rows = [r for r in rows if r.get("_SYSTEMD_USER_UNIT") != "init.scope"]
    if reason in ("crash_after_generation_intent", "http_500"):
        rows = [r for r in rows if int(r["__REALTIME_TIMESTAMP"]) / 1e6 >= start]
    if not rows or len({(r.get("_PID"), r.get("_BOOT_ID")) for r in rows}) != 1:
        raise LedgerBlocked("cancel_journal_identity_ambiguous")
    if any(r.get("_SYSTEMD_USER_UNIT") != "ollama.service" or not r.get("__CURSOR")
           or not re.fullmatch(r"[0-9a-f]{32}", str(r.get("_BOOT_ID")))
           or not str(r.get("_PID", "")).isdigit() for r in rows):
        raise LedgerBlocked("cancel_journal_source_invalid")
    times = [int(r["__REALTIME_TIMESTAMP"]) / 1e6 for r in rows]
    if times != sorted(times):
        raise LedgerBlocked("cancel_journal_out_of_order")
    messages = [r["MESSAGE"] for r in rows]
    posts = [i for i, m in enumerate(messages) if "[GIN]" in m and "POST" in m]
    launches = [i for i, m in enumerate(messages) if "processing task, is_child = 0" in m]
    cancels = [i for i, m in enumerate(messages) if "cancel task, id_task =" in m]
    if len(posts) != 1 or len(launches) != 1 or len(cancels) != 1:
        raise LedgerBlocked("cancel_journal_not_unique")
    post, launch, cancel = posts[0], launches[0], cancels[0]
    if reason in ("crash_after_generation_intent", "http_500"):
        if not re.search(r'\|\s*500\s*\|\s*[^|]+\|\s*127\.0\.0\.1\s*\|\s*POST\s+"/api/chat"', messages[post]):
            raise LedgerBlocked("cancel_requires_local_crash_500")
        elapsed_ok = 0 < times[post] - start <= 185
    else:
        timeout_90 = re.search(
            r'\|\s*500\s*\|\s*1m30s\s*\|\s*127\.0\.0\.1\s*\|\s*POST\s+"/api/chat"',
            messages[post])
        timeout_180 = re.search(
            r'\|\s*500\s*\|\s*3m0s\s*\|\s*127\.0\.0\.1\s*\|\s*POST\s+"/api/chat"',
            messages[post])
        if not timeout_90 and not timeout_180:
            raise LedgerBlocked("cancel_requires_local_timeout_500")
        elapsed = times[post] - start
        elapsed_ok = ((timeout_90 and 89 <= elapsed <= 93)
                      or (timeout_180 and 179 <= elapsed <= 183))
    task = re.search(r"id\s+(\d+)\s*\| task (\d+) \|", messages[launch])
    cancelled = re.search(r"id_task = (\d+)", messages[cancel])
    if not task or not cancelled or task[2] != cancelled[1]:
        raise LedgerBlocked("cancel_task_mismatch")
    release = [i for i, m in enumerate(messages) if "stop processing:" in m
               and re.search(r"id\s+" + task[1] + r"\s*\| task " + task[2] + r" \|", m)]
    idle = [i for i, m in enumerate(messages) if "all slots are idle" in m and i > cancel]
    if (not release or len(release) != 1 or not idle or not launch < post <= cancel < release[0] <= idle[-1]
            or not 0 <= times[launch] - start <= 15
            or not elapsed_ok
            or times[idle[-1]] - times[post] > 3
            or any("POST" in m or "processing task, is_child = 0" in m for m in messages[idle[-1]+1:])):
        raise LedgerBlocked("cancel_not_terminal_or_time_mismatch")
    return {"server_status": 500, "cancelled_task": task[2], "slot": task[1],
            "server_post_cursor": rows[post]["__CURSOR"], "idle_cursor": rows[idle[-1]]["__CURSOR"],
            "elapsed_until_server_error_s": times[post] - start}


def _evidence(ledger, attempt_id, journal, start, end, reader):
    verify_pins(ledger.plan["input_pins"] + ledger.plan["runtime_pins"])
    if ledger.db.execute("SELECT 1 FROM attempts WHERE state='started'").fetchone():
        raise LedgerBlocked("cancel_attempt_in_flight")
    attempt = ledger.db.execute("SELECT * FROM attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
    if (attempt is None or attempt["state"] != "uncertain" or attempt["tier"] != "local"
            or attempt["reason"] not in ("client_or_transport_error", "crash_after_generation_intent", "http_500")
            or attempt["response"] is not None
            or attempt["response_sha256"] is not None):
        raise LedgerBlocked("cancel_requires_local_uncertain_transport")
    slot = ledger.db.execute("SELECT * FROM slots WHERE slot_key=?", (attempt["slot_key"],)).fetchone()
    history = ledger.db.execute("SELECT * FROM attempts WHERE slot_key=?", (attempt["slot_key"],)).fetchall()
    http = [dict(r) for r in ledger.db.execute("SELECT * FROM http WHERE attempt_id=?", (attempt_id,))]
    expected_status = (500,) if attempt["reason"] == "http_500" else (None,)
    if (len(history) != 1 or slot["status"] != "uncertain" or slot["reason"] != attempt["reason"]
            or len(http) != 1 or http[0]["kind"] != "generation" or http[0]["status_code"] not in expected_status
            or http[0]["headers"] not in (None, "{}") or http[0]["output_tokens"] != 1024
            or float(http[0]["cost_usd"]) != 0
            or (ledger.job_dir / "transport" / (str(http[0]["http_id"]) + ".json")).exists()):
        raise LedgerBlocked("cancel_unsafe_slot_history_or_native_body")
    journal = Path(journal).resolve()
    data = journal.read_bytes()
    rows = _loads(data.decode())
    if rows != reader(start, end):
        raise LedgerBlocked("cancel_journal_differs_from_system_source")
    correlation = validate_cancel(rows, http[0]["created_at"], reason=attempt["reason"])
    expected = [dict(r) for r in ledger.db.execute("SELECT * FROM slots ORDER BY rowid")]
    for r in expected:
        if r["slot_key"] == attempt["slot_key"]:
            r.update(status="pending", reason="local_cancel_reconciled")
    return {"job": str(ledger.job_dir), "attempt": dict(attempt), "http": http,
            "journal": {"path": str(journal), "sha256": sha256(data).hexdigest(), "start": start, "end": end},
            "correlation": correlation, "history": _history(ledger), "snapshot": ledger.snapshot(),
            "expected_slots_after": _digest(expected), "extension_pins": extension_pins()}


def _unsent_evidence(ledger, attempt_id):
    verify_pins(ledger.plan["input_pins"] + ledger.plan["runtime_pins"])
    if ledger.db.execute("SELECT 1 FROM attempts WHERE state='started'").fetchone():
        raise LedgerBlocked("unsent_attempt_in_flight")
    attempt = ledger.db.execute("SELECT * FROM attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
    if (attempt is None or attempt["tier"] != "local" or attempt["state"] != "blocked"
            or attempt["reason"] != "worker_exception" or attempt["response"] is not None
            or attempt["response_sha256"] is not None):
        raise LedgerBlocked("unsent_requires_local_pre_dispatch_exception")
    history = ledger.db.execute("SELECT * FROM attempts WHERE slot_key=?", (attempt["slot_key"],)).fetchall()
    slot = ledger.db.execute("SELECT * FROM slots WHERE slot_key=?", (attempt["slot_key"],)).fetchone()
    if (len(history) != 1 or slot["status"] != "blocked" or slot["reason"] != "worker_exception"
            or ledger.db.execute("SELECT 1 FROM http WHERE attempt_id=?", (attempt_id,)).fetchone()):
        raise LedgerBlocked("unsent_requires_zero_http_and_no_prior_history")
    expected = [dict(r) for r in ledger.db.execute("SELECT * FROM slots ORDER BY rowid")]
    for r in expected:
        if r["slot_key"] == attempt["slot_key"]:
            r.update(status="pending", reason="local_cancel_reconciled")
    return {"mode": "local_zero_http_exception", "job": str(ledger.job_dir), "attempt": dict(attempt),
            "history": _history(ledger), "snapshot": ledger.snapshot(),
            "expected_slots_after": _digest(expected), "extension_pins": extension_pins()}


def _defer_evidence(ledger, attempt_id, journal, start, end, reader):
    verify_pins(ledger.plan["input_pins"] + ledger.plan["runtime_pins"])
    if ledger.db.execute("SELECT 1 FROM attempts WHERE state='started'").fetchone():
        raise LedgerBlocked("defer_attempt_in_flight")
    attempt = ledger.db.execute("SELECT * FROM attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
    if (attempt is None or attempt["state"] != "uncertain" or attempt["tier"] != "local"
            or attempt["reason"] != "http_500"
            or attempt["response"] is not None
            or attempt["response_sha256"] is not None):
        raise LedgerBlocked("defer_requires_local_uncertain_http_500")
    slot = ledger.db.execute("SELECT * FROM slots WHERE slot_key=?", (attempt["slot_key"],)).fetchone()
    history = ledger.db.execute("SELECT * FROM attempts WHERE slot_key=? ORDER BY rowid", (attempt["slot_key"],)).fetchall()
    http = [dict(r) for r in ledger.db.execute("SELECT * FROM http WHERE attempt_id=?", (attempt_id,))]
    if (len(history) < 2
            or any(h["tier"] != "local" or h["state"] != "uncertain" or h["reason"] != "http_500"
                   or h["response"] is not None or h["response_sha256"] is not None for h in history)
            or slot["status"] != "uncertain" or slot["reason"] != "http_500"
            or len(http) != 1 or http[0]["kind"] != "generation" or http[0]["status_code"] != 500
            or http[0]["headers"] not in (None, "{}") or http[0]["output_tokens"] != 1024
            or float(http[0]["cost_usd"]) != 0
            or (ledger.job_dir / "transport" / (str(http[0]["http_id"]) + ".json")).exists()):
        raise LedgerBlocked("defer_requires_repeated_local_http_500_history")
    journal = Path(journal).resolve()
    data = journal.read_bytes()
    rows = _loads(data.decode())
    if rows != reader(start, end):
        raise LedgerBlocked("defer_journal_differs_from_system_source")
    correlation = validate_cancel(rows, http[0]["created_at"], reason="http_500")
    expected = [dict(r) for r in ledger.db.execute("SELECT * FROM slots ORDER BY rowid")]
    for r in expected:
        if r["slot_key"] == attempt["slot_key"]:
            r.update(status="deferred_local_http_500", reason="repeated_local_http_500_deferred")
    return {"mode": "defer_repeated_local_http_500", "job": str(ledger.job_dir), "attempt": dict(attempt),
            "prior_http_500_attempts": len(history), "http": http,
            "journal": {"path": str(journal), "sha256": sha256(data).hexdigest(), "start": start, "end": end},
            "correlation": correlation, "history": _history(ledger), "snapshot": ledger.snapshot(),
            "expected_slots_after": _digest(expected), "extension_pins": extension_pins()}


def propose(job, attempt, output, *, registry_path=DEFAULT_REGISTRY, journal_reader=read_journal,
            zero_http=False, defer_repeated_http_500=False):
    with RecoveryLedger(job, registry_path=registry_path) as ledger:
        output = Path(output).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        if zero_http and defer_repeated_http_500:
            raise ValueError("Cannot combine zero_http and defer_repeated_http_500")
        if zero_http:
            proof = {"schema_version": SCHEMA, "actor": "assistant_session",
                     "evidence": _unsent_evidence(ledger, attempt)}
            _write_new(output, proof)
            return {"status": "PROPOSED_NOT_APPLIED", "sha256": sha256(output.read_bytes()).hexdigest()}
        row = ledger.db.execute("SELECT created_at, reason FROM attempts WHERE attempt_id=?", (attempt,)).fetchone()
        if row is None:
            raise LedgerBlocked("cancel_attempt_missing")
        when = datetime.fromisoformat(row[0]).astimezone(timezone.utc)
        end_offset = 190 if (defer_repeated_http_500 or row[1] in (
            "http_500", "crash_after_generation_intent", "client_or_transport_error")) else 100
        start, end = ((when + timedelta(seconds=s)).isoformat() for s in (-5, end_offset))
        output = Path(output).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        journal = output.with_suffix(".journal.json")
        _write_new(journal, journal_reader(start, end))
        evidence_fn = _defer_evidence if defer_repeated_http_500 else _evidence
        proof = {"schema_version": SCHEMA, "actor": "assistant_session", "evidence":
                 evidence_fn(ledger, attempt, journal, start, end, journal_reader)}
        _write_new(output, proof)
        return {"status": "PROPOSED_NOT_APPLIED", "sha256": sha256(output.read_bytes()).hexdigest()}


def apply(job, proof_path, expected_sha256, *, registry_path=DEFAULT_REGISTRY, journal_reader=read_journal):
    data = Path(proof_path).read_bytes()
    if sha256(data).hexdigest() != expected_sha256:
        raise LedgerBlocked("cancel_proof_hash_drift")
    proof = _loads(data.decode())
    if set(proof) != {"schema_version", "actor", "evidence"} or proof["schema_version"] != SCHEMA or proof["actor"] != "assistant_session":
        raise LedgerBlocked("cancel_invalid_proof")
    evidence = proof["evidence"]
    verify_pins(evidence["extension_pins"])
    if evidence["extension_pins"] != extension_pins():
        raise LedgerBlocked("cancel_extension_drift")
    attempt = evidence["attempt"]["attempt_id"]
    with RecoveryLedger(job, registry_path=registry_path) as ledger:
        if ledger.db.execute("SELECT 1 FROM sqlite_master WHERE name='local_cancel_events'").fetchone():
            existing = ledger.db.execute("SELECT * FROM local_cancel_events WHERE attempt_id=?", (attempt,)).fetchone()
            if existing:
                event = _loads(existing["event"])
                if _digest(event) != existing["event_sha256"] or existing["proposal_sha256"] != expected_sha256:
                    raise LedgerBlocked("cancel_event_drift")
                return {"status": "ALREADY_APPLIED", "event": event}
        mode = evidence.get("mode")
        if mode == "local_zero_http_exception":
            fresh = _unsent_evidence(ledger, attempt)
        elif mode == "defer_repeated_local_http_500":
            j = evidence["journal"]
            fresh = _defer_evidence(ledger, attempt, j["path"], j["start"], j["end"], journal_reader)
        else:
            j = evidence["journal"]
            fresh = _evidence(ledger, attempt, j["path"], j["start"], j["end"], journal_reader)
        if evidence != fresh:
            raise LedgerBlocked("cancel_stale_evidence")
        try:
            ledger.db.execute("BEGIN IMMEDIATE")
            ledger.db.execute("CREATE TABLE IF NOT EXISTS local_cancel_events (attempt_id TEXT PRIMARY KEY, proposal_sha256 TEXT, event TEXT, event_sha256 TEXT)")
            expected_status = "blocked" if mode == "local_zero_http_exception" else "uncertain"
            if mode == "defer_repeated_local_http_500":
                new_status, new_reason = "deferred_local_http_500", "repeated_local_http_500_deferred"
                return_status = "DEFERRED_REPEATED_LOCAL_HTTP_500_NO_DISPATCH"
            else:
                new_status, new_reason = "pending", "local_cancel_reconciled"
                return_status = "CANCEL_RECONCILED_PENDING_NO_DISPATCH"
            updated = ledger.db.execute("UPDATE slots SET status=?,reason=? WHERE slot_key=? AND status=?",
                                        (new_status, new_reason, evidence["attempt"]["slot_key"], expected_status))
            history, after = _history(ledger), ledger.snapshot()
            if (updated.rowcount != 1 or history["slots"] != evidence["expected_slots_after"]
                    or any(history[t] != evidence["history"][t] for t in TABLES if t != "slots")
                    or any(after[k] != v for k, v in evidence["snapshot"].items() if k not in {"slot_counts", "manual_blocked"})):
                raise LedgerBlocked("cancel_history_or_counter_changed")
            event = {"proposal": proof, "proposal_sha256": expected_sha256, "snapshot_after": after,
                     "history_after": history, "reservations_refunded": False, "original_attempt_preserved": True}
            ledger.db.execute("INSERT INTO local_cancel_events VALUES (?,?,?,?)", (attempt, expected_sha256, _dumps(event), _digest(event)))
            if _history(ledger) != history:
                raise LedgerBlocked("cancel_event_mutated_history")
            ledger.db.commit()
        except BaseException:
            ledger.db.rollback()
            raise
        return {"status": return_status, "event": event}
