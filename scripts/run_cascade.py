"""Chunked driver for the cascade label collection job.

The library pieces already exist and are tested (collect_cascade, cascade_transport,
ram_guard, eval_cascade). This module is only the loop that ties them together:
it walks the pinned plan order, runs one chunk at a time, honours the persisted
cooldown, and stops on low memory.

Deliberately NOT here: any change to the ledger schema, plan, or transport.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.collection_cloud_defer import DEFERRED_STATUS
from src.collection_ledger import Ledger, LedgerBlocked  # noqa: E402
from scripts.cascade_transport import CascadeRateLimited, make_generate, make_grade  # noqa: E402
from scripts.collect_cascade import collect_one  # noqa: E402
from scripts.ram_guard import RamGuard, read_mem_available_mib  # noqa: E402

# A cooldown is progress, not failure: Groq Free rate limits ~every 14 minutes.
# Only a long run of consecutive cooldowns means the quota is really exhausted.
MAX_COOLDOWNS = 60
MAX_FAILURES = 3


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def seconds_until(stamp) -> float:
    """Seconds remaining before a persisted not_before timestamp."""
    if not stamp:
        return 0.0
    try:
        target = datetime.fromisoformat(str(stamp))
    except (TypeError, ValueError):
        return 0.0
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    return max(0.0, (target - datetime.now(timezone.utc)).total_seconds())


def pending_ids(ledger, limit=None) -> list[str]:
    """IDs that still own at least one pending slot, in pinned plan order."""
    # A deferred slot leaves its higher tiers pending, but the ID can never progress.
    pending = {row["id"] for row in ledger.pending()}
    if ledger.snapshot()["slot_counts"].get(DEFERRED_STATUS):
        pending -= {json.loads(payload)["id"] for payload, in ledger.db.execute(
            "SELECT payload FROM slots WHERE status=?", (DEFERRED_STATUS,))}
    return _ordered_ids(ledger.plan, pending, limit)


def _ordered_ids(plan, pending, limit):
    ordered = [identifier for identifier in plan["ordered_ids"] if identifier in pending]
    return ordered if limit is None else ordered[:limit]


def dry_snapshot(job_dir, plan, limit):
    """Preview persisted state only. Opening Ledger would run crash recovery."""
    uri = (job_dir / "ledger.sqlite").as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        counts = dict(db.execute("SELECT status, COUNT(*) FROM slots GROUP BY status"))
        meta = dict(db.execute("SELECT key, value FROM meta WHERE key IN ('not_before','auxiliary_blocked')"))
        pending = {json.loads(payload)["id"] for payload, in db.execute(
            "SELECT payload FROM slots WHERE status='pending'")}
        pending -= {json.loads(payload)["id"] for payload, in db.execute(
            "SELECT payload FROM slots WHERE status=?", (DEFERRED_STATUS,))}
    planned = _ordered_ids(plan, pending, limit)
    return {
        "dry_run": True,
        "slot_counts": counts,
        "manual_blocked": bool(counts.get("uncertain") or counts.get("blocked")
                               or json.loads(meta.get("auxiliary_blocked", "false"))),
        "not_before": json.loads(meta["not_before"]),
        "total_ids": len(plan["ordered_ids"]),
        "pending_ids": len(planned),
        "sample": planned[:5],
    }


def run_ids(ledger, identifiers, chunk_id, generate, grade) -> dict:
    """Run one chunk. A cooldown stops the chunk without counting as a failure."""
    done = 0
    for identifier in identifiers:
        try:
            label = collect_one(ledger, identifier, chunk_id, generate, grade)
        except CascadeRateLimited:
            # Transport already closed the attempt and persisted not_before.
            return {"stopped": "rate_limit_cooldown", "done": done}
        except LedgerBlocked as exc:
            return {"stopped": f"ledger_blocked:{exc}", "done": done}
        if label is not None:
            done += 1
    return {"stopped": None, "done": done}


def append_log(path: Path, entry: dict) -> None:
    history = []
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        try:
            loaded = json.loads(path.read_text())
            if not isinstance(loaded, list):
                raise ValueError("log root must be a list")
            history = loaded
        except ValueError:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            backup = path.with_name(f"{path.name}.corrupt.{stamp}")
            os.replace(path, backup)
            history = []
    history.append(entry)
    payload = json.dumps(history, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _halt_cooldown_budget(log_path: Path, chunk_no: int, cooldowns: int) -> int:
    entry = {"chunk": chunk_no, "halted_at_chunk": chunk_no,
             "reason": "cooldown_budget_exhausted", "cooldowns": cooldowns}
    append_log(log_path, entry)
    print(json.dumps(entry, ensure_ascii=False))
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Chunked cascade collection driver")
    parser.add_argument("--job-dir", required=True)
    parser.add_argument("--registry", required=True)
    parser.add_argument("--proof", required=True, help="Free-plan evidence JSON")
    parser.add_argument("--proof-sha", required=True)
    parser.add_argument("--start", type=int, default=1, help="first chunk number")
    parser.add_argument("--count", type=int, default=1, help="how many chunks to run")
    parser.add_argument("--chunk-size", type=int, default=8)
    parser.add_argument("--ids-limit", type=int, default=None, help="cap total IDs this run")
    parser.add_argument("--tag", default="cascade")
    parser.add_argument("--log", default=None, help="JSON log path (defaults beside job dir)")
    parser.add_argument("--ram-mib", type=int, default=6144)
    parser.add_argument("--manual-grades", default=None,
                        help="hash-bound human grades JSON {slot_key: {value, response_text_sha256}}")
    parser.add_argument("--manual-grades-sha", default=None)
    parser.add_argument("--dry-run", action="store_true", help="list IDs, touch nothing")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    manual = None
    if args.manual_grades:
        import hashlib
        raw = Path(args.manual_grades).read_bytes()
        if hashlib.sha256(raw).hexdigest() != args.manual_grades_sha:
            raise SystemExit("manual_grades_sha_mismatch")
        manual = json.loads(raw)
    job_dir = Path(args.job_dir).resolve()
    plan = json.loads((job_dir / "plan.json").read_text())
    if not 1 <= args.chunk_size <= plan["chunk_max_ids"]:
        parser.error(f"--chunk-size must be between 1 and {plan['chunk_max_ids']} (plan chunk_max_ids)")
    if args.ids_limit is not None and args.ids_limit < 0:
        parser.error("--ids-limit must be non-negative")
    log_path = Path(args.log) if args.log else job_dir.parent / f"{job_dir.name}-loop-log.json"

    if args.dry_run:
        print(json.dumps(dry_snapshot(job_dir, plan, args.ids_limit), ensure_ascii=False, indent=2))
        return 0

    threshold = max(args.ram_mib, plan["memory_min_available_mib"])
    admitted = 0
    chunk_no, completed, cooldowns, failures = args.start, 0, 0, 0
    cooldown_counted = False
    while completed < args.count:
        take = args.chunk_size
        if args.ids_limit is not None:
            take = min(take, args.ids_limit - admitted)
            if take <= 0:
                break
        with Ledger(job_dir, registry_path=args.registry) as ledger:
            snapshot = ledger.snapshot()
        delay = seconds_until(snapshot.get("not_before"))
        counted_this_iter = cooldown_counted
        cooldown_counted = False
        if delay > 0:
            if not counted_this_iter:
                cooldowns += 1
                if cooldowns > MAX_COOLDOWNS:
                    return _halt_cooldown_budget(log_path, chunk_no, cooldowns)
            entry = {"chunk": chunk_no, "reason": "rate_limit_cooldown",
                     "not_before": snapshot.get("not_before"), "sleep_s": round(delay, 1),
                     "cooldowns": cooldowns}
            append_log(log_path, entry)
            print(json.dumps(entry, ensure_ascii=False))
            time.sleep(delay + 3)

        available = read_mem_available_mib()
        if available < threshold:
            entry = {"chunk": chunk_no, "halted_at_chunk": chunk_no,
                     "reason": "ram_below_threshold", "available_mib": available,
                     "threshold_mib": threshold}
            append_log(log_path, entry)
            print(json.dumps(entry, ensure_ascii=False))
            return 3

        with Ledger(job_dir, registry_path=args.registry) as ledger:
            targets = pending_ids(ledger, take)
        if not targets:
            entry = {"chunk": chunk_no, "finished": now_iso(), "reason": "no_pending_ids"}
            append_log(log_path, entry)
            print(json.dumps(entry, ensure_ascii=False))
            return 0

        chunk_id = f"{args.tag}-{chunk_no:04d}"
        entry = {"chunk": chunk_no, "chunk_id": chunk_id, "started": now_iso(),
                 "ids": len(targets)}
        guard = RamGuard(on_breach=lambda: None, threshold_mib=threshold)
        try:
            with Ledger(job_dir, registry_path=args.registry) as ledger, guard:
                generate = make_generate(ledger, plan, args.proof, args.proof_sha, ram_guard=guard)
                grade = make_grade(plan, manual)
                # Charge admitted IDs even if a review or cooldown interrupts the chunk.
                admitted += len(targets)
                entry.update(run_ids(ledger, targets, chunk_id, generate, grade))
                entry["slot_counts"] = ledger.snapshot()["slot_counts"]
        except LedgerBlocked as exc:
            entry.update(stopped=f"blocked:{exc}")
        except MemoryError:
            if not guard.breached.is_set():
                raise
        low_ram = guard.breached.is_set() or entry.get("stopped") in (
            "ledger_blocked:cascade_low_ram", "blocked:cascade_low_ram")
        if low_ram:
            entry.update(halted_at_chunk=chunk_no, reason="ram_below_threshold", threshold_mib=threshold)
        entry["finished"] = now_iso()
        append_log(log_path, entry)
        print(json.dumps(entry, ensure_ascii=False))
        if low_ram:
            return 3

        if entry.get("stopped") == "rate_limit_cooldown":
            cooldowns += 1
            if cooldowns > MAX_COOLDOWNS:
                return _halt_cooldown_budget(log_path, chunk_no, cooldowns)
            cooldown_counted = True
            # Ledger marks the chunk_id as stopped on any non-complete outcome, so a
            # cooldown must be retried under a NEW chunk id or it stays blocked forever.
            chunk_no += 1
            continue
        if entry.get("stopped"):
            failures += 1
            if failures >= MAX_FAILURES:
                entry = {"chunk": chunk_no, "halted_at_chunk": chunk_no,
                         "reason": "repeated_chunk_failure", "failures": failures}
                append_log(log_path, entry)
                print(json.dumps(entry, ensure_ascii=False))
                return 4
            continue
        failures = 0
        completed += 1
        chunk_no += 1

    print(json.dumps({"completed_chunks": completed, "last_chunk": chunk_no - 1,
                      "log": str(log_path)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
