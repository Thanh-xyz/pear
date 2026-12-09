"""Propose or apply one hash-bound metadata-only recovery; no network calls."""
import argparse
import json
from pathlib import Path

from src.collection_recovery import apply_recovery, prepare_recovery


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("propose", "apply"))
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--proposal", type=Path, required=True)
    parser.add_argument("--attempt")
    parser.add_argument("--sha256")
    args = parser.parse_args(argv)
    if args.command == "propose" and not args.attempt:
        parser.error("propose requires --attempt")
    if args.command == "apply" and not args.sha256:
        parser.error("apply requires --sha256")
    try:
        result = (prepare_recovery(args.job, args.attempt, args.proposal) if args.command == "propose"
                  else apply_recovery(args.job, args.proposal, args.sha256))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except Exception as error:
        print(json.dumps({"status": "RECOVERY_REFUSED", "error_class": type(error).__name__}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
