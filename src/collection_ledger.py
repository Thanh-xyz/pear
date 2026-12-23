"""Durable collection intents and reservations; no network or secret access.

An HTTP reservation is committed before transport and is never refunded. A
generation intent without an atomically committed response is uncertain after a
crash, so opening the ledger cannot silently repeat it. The fixed registry also
prevents a second job directory from resetting the same job's allocation.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from hashlib import sha256
import fcntl
import json
import math
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import quote
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = ROOT / "data/processed/label-collection-registry.json"
SCHEMA = "collection-ledger-v1"
KINDS = {"metadata", "local_tags", "generation"}
TIERS = {"local", "flash", "pro"}


class LedgerBlocked(RuntimeError):
    """Admission stopped before another request; prior reservations persist."""


def _dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _loads(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result
    return json.loads(text, object_pairs_hook=unique,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Nonfinite JSON")))


def _digest(value):
    return sha256(_dumps(value).encode()).hexdigest()


def _fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_new(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        stream.write(_dumps(value) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def _write_registry(path, registry):
    temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        _write_new(temporary, registry)
        os.replace(temporary, path)
        _fsync_dir(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def _registry(path):
    if not path.exists():
        return {"schema_version": SCHEMA, "jobs": {}}
    try:
        registry = _loads(path.read_text())
        if (registry.get("schema_version") != SCHEMA or not isinstance(registry.get("jobs"), dict)
                or any(not isinstance(v, dict) for v in registry["jobs"].values())):
            raise ValueError("Invalid registry schema")
        return registry
    except (ValueError, AttributeError) as error:
        raise LedgerBlocked("registry_invalid") from error


@contextmanager
def _lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise LedgerBlocked("collection_locked") from error
        try:
            yield stream
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _policy(plan):
    policy = plan.get("policy")
    if not isinstance(policy, dict):
        raise ValueError("Plan needs policy")
    for key in ("max_http", "max_generation_attempts", "max_output_tokens", "max_aux_http"):
        value = policy.get(key)
        if type(value) is not int or value < (0 if key == "max_aux_http" else 1):
            raise ValueError("Invalid " + key)
    _money(policy.get("max_modeled_cost_usd"))
    return policy


def _money(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("Reservation cost must be a finite nonnegative number")
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise ValueError("Reservation cost must be a finite nonnegative number")
    return number


def _utc(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(value):
            raise ValueError("Invalid UTC timestamp")
        value = datetime.fromtimestamp(value, timezone.utc)
    elif isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("An aware UTC timestamp is required")
    return value.astimezone(timezone.utc)


def _reason(value, fallback):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}", value) else fallback


def _safe_headers(headers):
    result = {}
    numeric = {"x-ratelimit-limit-requests", "x-ratelimit-limit-tokens",
               "x-ratelimit-remaining-requests", "x-ratelimit-remaining-tokens"}
    resets = {"x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"}
    for name, value in (headers or {}).items():
        name, value = str(name).lower(), str(value)
        if len(value) > 100:
            continue
        if name in numeric and re.fullmatch(r"[0-9]+", value):
            result[name] = value
        elif name in resets and re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?(?:ns|us|ms|s|m|h|d))+", value):
            result[name] = value
        elif name == "retry-after":
            if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
                result[name] = value
            else:
                try:
                    parsed = parsedate_to_datetime(value)
                    if parsed.tzinfo is not None:
                        result[name] = parsed.astimezone(timezone.utc).isoformat()
                except (ValueError, TypeError, OverflowError):
                    pass
    return result


def active_collection(dataset_sha256, registry_path=DEFAULT_REGISTRY):
    """Read registered allocations, including initialization tombstones.

    A completed allocation still owns its original scope; it must not be replayed
    through the legacy launcher. This is coordination, not a filesystem sandbox.
    """
    registry = _registry(Path(registry_path).resolve())
    return [dict(job_key=key, **value) for key, value in registry["jobs"].items()
            if value.get("dataset_sha256") == dataset_sha256]


@contextmanager
def registry_gate(registry_path=DEFAULT_REGISTRY):
    """Shared exclusive gate for both legacy and resumable dispatch paths."""
    path = Path(registry_path).resolve()
    with _lock(path.with_suffix(path.suffix + ".lock")):
        yield


def snapshot_runtime(job_dir, pins):
    """Publish verified bytes together without replacing an existing snapshot."""
    from hashlib import sha256
    from tempfile import TemporaryDirectory

    target = Path(job_dir) / 'runtime'
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    with TemporaryDirectory(dir=job_dir) as staging:
        for pin in pins:
            source = Path(pin['path'])
            content = source.read_bytes()
            if sha256(content).hexdigest() != pin['sha256']:
                raise ValueError('Collection input/source hash drift: ' + source.name)
            with (Path(staging) / source.name).open('xb') as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
        _fsync_dir(Path(staging))
        Path(staging).rename(target)
        _fsync_dir(Path(job_dir))


def initialize(job_dir, plan, slots, registry_path=DEFAULT_REGISTRY):
    """Register and create one immutable allocation; never reuse an old root."""
    job_dir, registry_path = Path(job_dir).resolve(), Path(registry_path).resolve()
    if not isinstance(plan, dict) or not isinstance(plan.get("job_key"), str) or not plan["job_key"]:
        raise ValueError("Plan needs job_key")
    if not isinstance(plan.get("dataset_sha256"), str) or not plan["dataset_sha256"]:
        raise ValueError("Plan needs dataset_sha256")
    _policy(plan)
    _dumps(plan)
    if not isinstance(slots, list) or not slots:
        raise ValueError("Nonempty slots required")
    seen, pairs = set(), set()
    for slot in slots:
        if (not isinstance(slot, dict) or not isinstance(slot.get("slot_key"), str)
                or not slot["slot_key"] or not isinstance(slot.get("id"), str) or not slot["id"]
                or slot.get("tier") not in TIERS or slot["slot_key"] in seen
                or (slot["id"], slot["tier"]) in pairs):
            raise ValueError("Invalid or duplicate slot")
        seen.add(slot["slot_key"])
        pairs.add((slot["id"], slot["tier"]))
        _dumps(slot)
    plan_hash, slots_hash = _digest(plan), _digest(slots)
    with registry_gate(registry_path):
        registry = _registry(registry_path)
        if plan["job_key"] in registry["jobs"]:
            raise LedgerBlocked("job_key_already_registered")
        if any(entry.get("dataset_sha256") == plan["dataset_sha256"] for entry in registry["jobs"].values()):
            raise LedgerBlocked("dataset_allocation_already_registered")
        if job_dir.exists():
            raise LedgerBlocked("job_directory_exists")
        # A crash during initialization leaves this registration in place. It
        # cannot be re-created at a new root with fresh counters.
        registry["jobs"][plan["job_key"]] = dict(job_dir=str(job_dir), plan_sha256=plan_hash,
            dataset_sha256=plan["dataset_sha256"], state="INITIALIZING")
        _write_registry(registry_path, registry)
        job_dir.mkdir(parents=True, exist_ok=False)
        _write_new(job_dir / "plan.json", plan)
        _write_new(job_dir / "slots.json", slots)
        if plan.get('runtime_pins'):
            snapshot_runtime(job_dir, plan['runtime_pins'])
        connection = sqlite3.connect(job_dir / "ledger.sqlite")
        try:
            connection.execute("PRAGMA synchronous=FULL")
            connection.executescript("""
                CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE slots (slot_key TEXT PRIMARY KEY, position INTEGER UNIQUE NOT NULL,
                    payload TEXT NOT NULL, status TEXT NOT NULL, reason TEXT);
                CREATE TABLE attempts (attempt_id TEXT PRIMARY KEY, slot_key TEXT NOT NULL, tier TEXT NOT NULL,
                    chunk_id TEXT NOT NULL, state TEXT NOT NULL, response TEXT, response_sha256 TEXT,
                    reason TEXT, created_at TEXT NOT NULL);
                CREATE TABLE http (http_id INTEGER PRIMARY KEY, attempt_id TEXT,
                    kind TEXT NOT NULL, output_tokens INTEGER NOT NULL, cost_usd TEXT NOT NULL,
                    status_code INTEGER, headers TEXT, created_at TEXT NOT NULL);
                CREATE TABLE stopped_chunks (chunk_id TEXT PRIMARY KEY, reason TEXT NOT NULL);
            """)
            with connection:
                connection.executemany("INSERT INTO meta VALUES (?,?)", [
                    ("schema_version", SCHEMA), ("plan_sha256", plan_hash), ("slots_sha256", slots_hash),
                    ("not_before", "null")])
                connection.executemany("INSERT INTO slots VALUES (?,?,?,?,NULL)",
                    [(s["slot_key"], index, _dumps(s), "pending") for index, s in enumerate(slots)])
        finally:
            connection.close()
        _fsync_dir(job_dir)
        registry["jobs"][plan["job_key"]]["state"] = "ACTIVE"
        _write_registry(registry_path, registry)
    return dict(job_dir=str(job_dir), plan_sha256=plan_hash, slots=len(slots))


class Ledger:
    """Exclusive context for one job's resumable, nonrefundable reservations."""

    def __init__(self, job_dir, registry_path=DEFAULT_REGISTRY, *, clock=None):
        self.job_dir = Path(job_dir).resolve()
        self.registry_path = Path(registry_path).resolve()
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.plan = None
        self.db = None
        self._locks = []

    def __enter__(self):
        if self.db is not None:
            raise LedgerBlocked("ledger_already_open")
        try:
            if not self.job_dir.is_dir() or not (self.job_dir / "ledger.sqlite").is_file():
                raise LedgerBlocked("ledger_missing_no_reset")
            for path in (self.registry_path.with_suffix(self.registry_path.suffix + ".lock"),
                         self.job_dir / ".lock"):
                lock = _lock(path)
                lock.__enter__()
                self._locks.append(lock)
            self.plan = _loads((self.job_dir / "plan.json").read_text())
            self.policy = _policy(self.plan)
            entry = _registry(self.registry_path)["jobs"].get(self.plan["job_key"])
            if (not entry or entry.get("state") != "ACTIVE" or entry.get("job_dir") != str(self.job_dir)
                    or entry.get("plan_sha256") != _digest(self.plan)
                    or entry.get("dataset_sha256") != self.plan["dataset_sha256"]):
                raise LedgerBlocked("registry_identity_drift")
            self.db = sqlite3.connect("file:" + quote(str(self.job_dir / "ledger.sqlite")) + "?mode=rw", uri=True)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA synchronous=FULL")
            meta = dict(self.db.execute("SELECT key,value FROM meta").fetchall())
            slots = _loads((self.job_dir / "slots.json").read_text())
            actual = [_loads(row[0]) for row in self.db.execute("SELECT payload FROM slots ORDER BY position")]
            if (meta.get("schema_version") != SCHEMA or meta.get("plan_sha256") != _digest(self.plan)
                    or meta.get("slots_sha256") != _digest(slots) or actual != slots):
                raise LedgerBlocked("immutable_job_drift")
            self._plan_sha256 = meta["plan_sha256"]
            self._recover()
            return self
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None
        while self._locks:
            self._locks.pop().__exit__(None, None, None)

    def __exit__(self, *exc):
        self.close()

    def _open(self):
        if self.db is None:
            raise LedgerBlocked("ledger_not_open")

    def _time(self):
        return _utc(self.clock())

    def _recover(self):
        for attempt in self.db.execute("SELECT * FROM attempts WHERE state='started'").fetchall():
            generation = self.db.execute("SELECT 1 FROM http WHERE attempt_id=? AND kind='generation'",
                                         (attempt["attempt_id"],)).fetchone()
            state, status = ("uncertain", "uncertain") if generation else ("not_sent", "pending")
            reason = "crash_after_generation_intent" if generation else "crash_before_generation_intent"
            if not generation and self.db.execute("SELECT 1 FROM http WHERE attempt_id=? AND status_code>=300",
                                                  (attempt["attempt_id"],)).fetchone():
                state, status, reason = "blocked", "blocked", "crash_after_rejected_metadata"
            with self.db:
                self.db.execute("UPDATE attempts SET state=?,reason=? WHERE attempt_id=?",
                                (state, reason, attempt["attempt_id"]))
                self.db.execute("UPDATE slots SET status=?,reason=? WHERE slot_key=?",
                                (status, reason, attempt["slot_key"]))
                self.db.execute("INSERT OR REPLACE INTO stopped_chunks VALUES (?,?)", (attempt["chunk_id"], reason))

    def pending(self):
        self._open()
        return [_loads(row[0]) for row in self.db.execute("SELECT payload FROM slots WHERE status='pending' ORDER BY position")]

    def snapshot(self):
        self._open()
        rows = self.db.execute("SELECT kind,output_tokens,cost_usd FROM http").fetchall()
        counts = {r[0]: r[1] for r in self.db.execute("SELECT status,COUNT(*) FROM slots GROUP BY status")}
        not_before = _loads(self.db.execute("SELECT value FROM meta WHERE key='not_before'").fetchone()[0])
        auxiliary_blocked = self.db.execute("SELECT value FROM meta WHERE key='auxiliary_blocked'").fetchone()
        costs = sum((Decimal(r["cost_usd"]) for r in rows), Decimal(0))
        last = {}
        for row in self.db.execute("""SELECT a.tier,MAX(h.created_at) AS created_at FROM http h
                JOIN attempts a ON h.attempt_id=a.attempt_id
                WHERE h.kind='generation' GROUP BY a.tier"""):
            last[row["tier"]] = _utc(row["created_at"]).timestamp()
        return dict(http=len(rows), generation_attempts=sum(r["kind"] == "generation" for r in rows),
                    output_tokens_reserved=sum(r["output_tokens"] for r in rows),
                    modeled_cost_reserved_usd=float(costs), modeled_cost_reserved_decimal=str(costs),
                    aux_http=sum(r["kind"] == "local_tags" for r in rows), slot_counts=counts,
                    not_before=not_before,
                    not_before_epoch=_utc(not_before).timestamp() if not_before is not None else None,
                    manual_blocked=bool(counts.get("uncertain", 0) or counts.get("blocked", 0)
                                        or (auxiliary_blocked and _loads(auxiliary_blocked[0]))),
                    last_generation_at=last,
                    policy=dict(self.policy))

    def _admit(self, chunk_id=None):
        if (_digest(self.plan) != self._plan_sha256
                or _digest(_loads((self.job_dir / "plan.json").read_text())) != self._plan_sha256):
            raise LedgerBlocked("immutable_plan_drift")
        state = self.snapshot()
        if state["manual_blocked"]:
            raise LedgerBlocked("unresolved_attempts_require_reconciliation")
        if state["not_before"] is not None and self._time() < _utc(state["not_before"]):
            raise LedgerBlocked("rate_limit_cooldown")
        if chunk_id is not None and self.db.execute("SELECT 1 FROM stopped_chunks WHERE chunk_id=?", (chunk_id,)).fetchone():
            raise LedgerBlocked("chunk_already_stopped")
        return state

    def begin_attempt(self, slot_key, chunk_id):
        self._open()
        if not isinstance(chunk_id, str) or not chunk_id:
            raise ValueError("chunk_id required")
        self._admit(chunk_id)
        if self.db.execute("SELECT 1 FROM attempts WHERE state='started'").fetchone():
            raise LedgerBlocked("another_attempt_in_flight")
        slot = self.db.execute("SELECT status,payload FROM slots WHERE slot_key=?", (slot_key,)).fetchone()
        if slot is None or slot[0] != "pending":
            raise LedgerBlocked("slot_not_pending")
        attempt_id = uuid4().hex
        with self.db:
            self.db.execute("INSERT INTO attempts VALUES (?,?,?,?,'started',NULL,NULL,NULL,?)",
                            (attempt_id, slot_key, _loads(slot["payload"])["tier"], chunk_id, self._time().isoformat()))
            self.db.execute("UPDATE slots SET status='reserved',reason=NULL WHERE slot_key=?", (slot_key,))
        return attempt_id

    def reserve_http(self, attempt_id, kind, output_tokens=0, cost_usd=0):
        self._open()
        if kind not in KINDS or type(output_tokens) is not int or output_tokens < 0:
            raise ValueError("Invalid HTTP reservation")
        cost = _money(cost_usd)
        if kind != "generation" and (output_tokens or cost):
            raise ValueError("Only generation can reserve output/USD")
        if kind == "generation" and output_tokens < 1:
            raise ValueError("Generation requires a positive output reservation")
        if attempt_id is None:
            if kind != "local_tags":
                raise ValueError("Native HTTP requires an attempt")
            state = self._admit()
        else:
            attempt = self.db.execute("SELECT * FROM attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
            if attempt is None or attempt["state"] != "started" or kind == "local_tags":
                raise LedgerBlocked("http_attempt_not_active")
            state = self._admit(attempt["chunk_id"])
            if self.db.execute("SELECT 1 FROM http WHERE attempt_id=? AND kind=?", (attempt_id, kind)).fetchone():
                raise LedgerBlocked("duplicate_http_for_attempt")
            if kind == "metadata" and self.db.execute("SELECT 1 FROM http WHERE attempt_id=? AND kind='generation'", (attempt_id,)).fetchone():
                raise LedgerBlocked("metadata_after_generation")
        if state["http"] >= self.policy["max_http"]:
            raise LedgerBlocked("global_http_cap")
        if kind == "local_tags" and state["aux_http"] >= self.policy["max_aux_http"]:
            raise LedgerBlocked("global_aux_http_cap")
        if kind == "generation" and state["generation_attempts"] >= self.policy["max_generation_attempts"]:
            raise LedgerBlocked("global_generation_cap")
        if state["output_tokens_reserved"] + output_tokens > self.policy["max_output_tokens"]:
            raise LedgerBlocked("global_output_cap")
        if Decimal(state["modeled_cost_reserved_decimal"]) + cost > _money(self.policy["max_modeled_cost_usd"]):
            raise LedgerBlocked("global_modeled_cost_cap")
        with self.db:
            cursor = self.db.execute("INSERT INTO http(attempt_id,kind,output_tokens,cost_usd,created_at) VALUES (?,?,?,?,?)",
                (attempt_id, kind, output_tokens, str(cost), self._time().isoformat()))
        return cursor.lastrowid

    def http_result(self, http_id, status_code, headers=None):
        self._open()
        if type(status_code) is not int or not 100 <= status_code <= 599:
            raise ValueError("Invalid HTTP status")
        safe = _dumps(_safe_headers(headers))
        row = self.db.execute("SELECT status_code,headers,kind FROM http WHERE http_id=?", (http_id,)).fetchone()
        if row is None:
            raise LedgerBlocked("http_without_reservation")
        if row[0] is not None:
            if (row[0], row[1]) == (status_code, safe):
                return
            raise LedgerBlocked("http_result_already_recorded")
        with self.db:
            self.db.execute("UPDATE http SET status_code=?,headers=? WHERE http_id=?", (status_code, safe, http_id))
            if row["kind"] == "local_tags" and status_code != 200:
                # Auxiliary requests have no slot/attempt. Persist their stop
                # together with the HTTP result so reopen cannot lose a 429.
                cooldown = None
                if status_code == 429:
                    retry = _loads(safe).get("retry-after")
                    if retry is not None:
                        now = self._time()
                        try:
                            seconds = float(retry)
                            candidate = _utc(now.timestamp() + seconds)
                        except (ValueError, TypeError, OverflowError):
                            try:
                                candidate = _utc(retry)
                            except (ValueError, TypeError, OverflowError):
                                candidate = None
                        if candidate is not None and 0 <= (candidate - now).total_seconds() <= 86400:
                            cooldown = _utc(max(candidate.timestamp(), now.timestamp() + 60.001))
                if cooldown is None:
                    self.db.execute("INSERT OR REPLACE INTO meta VALUES ('auxiliary_blocked','true')")
                else:
                    previous = _loads(self.db.execute("SELECT value FROM meta WHERE key='not_before'").fetchone()[0])
                    if previous is not None:
                        cooldown = max(cooldown, _utc(previous))
                    self.db.execute("UPDATE meta SET value=? WHERE key='not_before'", (_dumps(cooldown.isoformat()),))

    def finish_attempt(self, attempt_id, outcome, response=None, reason=None, not_before=None):
        self._open()
        if outcome not in {"complete", "rate_limited", "not_sent", "uncertain", "blocked"}:
            raise ValueError("Unknown attempt outcome")
        if response is not None and outcome != "complete":
            raise ValueError("Only complete outcomes may store a response")
        attempt = self.db.execute("SELECT * FROM attempts WHERE attempt_id=?", (attempt_id,)).fetchone()
        if attempt is None:
            raise LedgerBlocked("attempt_missing")
        body = _dumps(response) if response is not None else None
        if attempt["state"] != "started":
            if outcome == "complete" and attempt["state"] == "complete" and attempt["response"] == body:
                return
            raise LedgerBlocked("attempt_already_finished")
        generation = self.db.execute("SELECT status_code FROM http WHERE attempt_id=? AND kind='generation'", (attempt_id,)).fetchone()
        slot = _loads(self.db.execute("SELECT payload FROM slots WHERE slot_key=?", (attempt["slot_key"],)).fetchone()[0])
        status, safe_reason = outcome, None
        cooldown = None
        if outcome == "complete":
            if (not isinstance(response, dict) or response.get("id") != slot["id"] or response.get("tier") != slot["tier"]
                    or response.get("error") or generation is None or generation[0] != 200
                    or any(response.get(k) != slot[k] for k in ("model", "generation_config_sha256") if k in slot)):
                raise LedgerBlocked("response_identity_or_http_mismatch")
        elif outcome == "not_sent":
            if generation is not None:
                raise LedgerBlocked("generation_intent_cannot_be_not_sent")
            status = "pending"
        elif outcome == "uncertain":
            if generation is None:
                # Without a generation HTTP reservation, no POST was dispatched; avoid locking the whole job.
                if self.db.execute("SELECT 1 FROM http WHERE attempt_id=? AND status_code>=300",
                                   (attempt_id,)).fetchone():
                    outcome, status = "blocked", "blocked"
                else:
                    outcome, status = "not_sent", "pending"
        elif outcome == "rate_limited":
            statuses = [r[0] for r in self.db.execute("SELECT status_code FROM http WHERE attempt_id=? ORDER BY http_id", (attempt_id,))]
            if not statuses or statuses[-1] != 429 or (generation is not None and generation[0] == 200):
                raise LedgerBlocked("rate_limit_without_rejected_http")
            if not_before is not None:
                cooldown = _utc(not_before)
            if cooldown is None or cooldown <= self._time():
                # No reliable future Retry-After: retain a reconciliation block.
                status, outcome, safe_reason = "blocked", "blocked", "rate_limit_reset_unknown"
            else:
                status = "pending"
        if safe_reason is None:
            safe_reason = _reason(reason, outcome)
        with self.db:
            self.db.execute("UPDATE attempts SET state=?,response=?,response_sha256=?,reason=? WHERE attempt_id=?",
                (outcome, body, sha256(body.encode()).hexdigest() if body else None, safe_reason, attempt_id))
            self.db.execute("UPDATE slots SET status=?,reason=? WHERE slot_key=?", (status, safe_reason, attempt["slot_key"]))
            if outcome != "complete":
                self.db.execute("INSERT OR REPLACE INTO stopped_chunks VALUES (?,?)", (attempt["chunk_id"], safe_reason))
            if cooldown is not None:
                previous = _loads(self.db.execute("SELECT value FROM meta WHERE key='not_before'").fetchone()[0])
                if previous is not None:
                    cooldown = max(cooldown, _utc(previous))
                self.db.execute("UPDATE meta SET value=? WHERE key='not_before'", (_dumps(cooldown.isoformat()),))

    def responses(self, chunk_id=None):
        self._open()
        query, values = "SELECT response,response_sha256 FROM attempts WHERE state='complete'", ()
        if chunk_id is not None:
            query += " AND chunk_id=?"
            values = (chunk_id,)
        query += " ORDER BY rowid"
        result = []
        for row in self.db.execute(query, values):
            if row[0] is None or sha256(row[0].encode()).hexdigest() != row[1]:
                raise LedgerBlocked("stored_response_hash_drift")
            result.append(_loads(row[0]))
        return result

    def attempt_records(self):
        """Safe diagnostic view; response text stays in responses()."""
        self._open()
        return [dict(row) for row in self.db.execute("""SELECT attempt_id,slot_key,chunk_id,
            state,reason,created_at,response_sha256 FROM attempts ORDER BY rowid""")]
