"""Verify a next packet offline by default; execute only with explicit admission."""
from __future__ import annotations

import argparse
import json
from src.next_run_launcher import launch_packet, run_worker, verify_packet


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet")
    parser.add_argument("--packet-sha256")
    parser.add_argument("--admission")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--worker", help=argparse.SUPPRESS)
    parser.add_argument("--tier", choices=("local", "flash", "pro"), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.worker:
        if not args.tier or args.execute or args.packet or args.packet_sha256 or args.admission:
            parser.error("Worker requires only --worker session and --tier")
        return run_worker(args.worker, args.tier)
    if not args.packet or not args.packet_sha256 or args.tier:
        parser.error("Require --packet and exact --packet-sha256")
    if args.execute:
        if not args.admission:
            parser.error("--execute requires a fresh --admission proof")
        result = launch_packet(args.packet, args.packet_sha256, args.admission)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] == "COLLECTION_COMPLETE_REVIEW_PENDING" else 2
    if args.admission:
        parser.error("Use the quota-admission audit to inspect proof; execution is explicit")
    packet = verify_packet(args.packet, args.packet_sha256)
    print(json.dumps(dict(status="PASS_OFFLINE_VERIFICATION_NOT_ADMITTED",
        packet_sha256=args.packet_sha256, generation_cap=packet["total_generation_cap"],
        native_http_cap=packet["total_native_http_cap"], total_http_cap=packet["total_http_cap"],
        runtime_claims_created=False, project_http_requests=0, model_generations=0), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
