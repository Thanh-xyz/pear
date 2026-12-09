"""Prepare/status/export offline; run one bounded resumable collection chunk."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.resumable_collection import (collect_chunk, consume_worker_ticket, export_collection, prepare_collection,
                                      supervise_chunk)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "status", "run", "export", "worker"))
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--data", type=Path)
    parser.add_argument("--contract", type=Path)
    parser.add_argument("--response-manifest", type=Path)
    parser.add_argument("--free-evidence", type=Path)
    parser.add_argument("--free-sha256")
    parser.add_argument("--max-ids", type=int, default=1)
    parser.add_argument("--deadline-seconds", type=float, default=240)
    parser.add_argument("--session-ticket", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.command in ("prepare", "run", "worker") and not (args.free_evidence and args.free_sha256):
        parser.error("Fresh hash-bound --free-evidence and --free-sha256 required")
    try:
        if args.command == "prepare":
            if not (args.data and args.contract and args.response_manifest):
                parser.error("Prepare requires --data --contract --response-manifest")
            plan = prepare_collection(args.data, args.contract, args.response_manifest, args.job,
                                      args.free_evidence, args.free_sha256)
            result = {"status": "PREPARED_NOT_DISPATCHED", "job": str(args.job.resolve()),
                      "missing_slots": plan["missing_slots"], "policy": plan["policy"]}
        elif args.command == "status":
            from src.collection_ledger import Ledger
            with Ledger(args.job) as ledger:
                result = {"status": "DURABLE_STATUS", **ledger.snapshot(),
                          "completed_responses": len(ledger.responses())}
        elif args.command == "export":
            result = export_collection(args.job)
        elif args.command == "worker":
            consume_worker_ticket(args.session_ticket, args.job, args.free_evidence, args.free_sha256,
                                  args.max_ids, args.deadline_seconds)
            result = collect_chunk(args.job, args.free_evidence, args.free_sha256,
                                   max_ids=args.max_ids, deadline_seconds=args.deadline_seconds)
        else:
            result = supervise_chunk(args.job, args.free_evidence, args.free_sha256,
                                      max_ids=args.max_ids, deadline_seconds=args.deadline_seconds)
            result["export"] = export_collection(args.job)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if result.get("status") in ("PREPARED_NOT_DISPATCHED", "DURABLE_STATUS", "LABELS_COMPLETE",
                    "LABELS_INCOMPLETE", "CHUNK_COLLECTED_REVIEW_PENDING") or (args.command == "run" and result.get("returncode") == 0) else 2
    except Exception as error:
        # Provider/library exception text may include credentials or error bodies.
        # Persisted attempts/HTTP status explain the failure without copying it.
        print(json.dumps({"status": "STOPPED", "error_class": type(error).__name__}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
