"""Explicit cancellation recovery and bounded collection with operational proof."""
import argparse
import json
from pathlib import Path

from src.collection_extended import operational_proof, supervise, worker
from src.collection_local_recovery import apply, propose
from src.resumable_collection import consume_worker_ticket, export_collection


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("proof", "propose", "propose-unsent", "propose-defer", "apply", "run", "worker"))
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("--proof-sha256")
    parser.add_argument("--attempt")
    parser.add_argument("--free-evidence", type=Path)
    parser.add_argument("--free-sha256")
    parser.add_argument("--max-ids", type=int, default=8)
    parser.add_argument("--deadline-seconds", type=float, default=1800)
    parser.add_argument("--session-ticket", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "proof":
            result = {"status": "OPERATIONAL_PROOF_NO_DISPATCH", "sha256": operational_proof(args.job, args.proof)}
        elif args.command in ("propose", "propose-unsent", "propose-defer"):
            if not args.attempt:
                parser.error("--attempt required")
            result = propose(args.job, args.attempt, args.proof,
                             zero_http=args.command == "propose-unsent",
                             defer_repeated_http_500=args.command == "propose-defer")
        elif args.command == "apply":
            result = apply(args.job, args.proof, args.proof_sha256)
        else:
            if not (args.free_evidence and args.free_sha256 and args.proof_sha256):
                parser.error("free evidence and operational proof hashes required")
            if args.command == "worker":
                consume_worker_ticket(args.session_ticket, args.job, args.free_evidence, args.free_sha256,
                                      args.max_ids, args.deadline_seconds)
                result = worker(args.job, args.free_evidence, args.free_sha256, args.proof,
                                args.proof_sha256, args.max_ids, args.deadline_seconds)
            else:
                result = supervise(args.job, args.free_evidence, args.free_sha256, args.proof,
                                   args.proof_sha256, args.max_ids, args.deadline_seconds)
                result["export"] = export_collection(args.job)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0 if result.get("returncode", 0) == 0 and not result.get("status", "").startswith("STOPPED") else 2
    except Exception as error:
        print(json.dumps({"status": "REFUSED", "error_class": type(error).__name__}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
