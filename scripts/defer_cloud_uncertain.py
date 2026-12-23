"""Propose or apply one hash-bound defer-only disposition for an uncertain cloud POST."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.collection_cloud_defer import apply_defer, propose_defer
from src.collection_ledger import DEFAULT_REGISTRY


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("propose", "apply"))
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--proposal", type=Path, required=True)
    parser.add_argument("--attempt")
    parser.add_argument("--sha256")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    args = parser.parse_args(argv)
    if args.command == "propose" and not args.attempt:
        parser.error("propose requires --attempt")
    if args.command == "apply" and not args.sha256:
        parser.error("apply requires --sha256")
    try:
        result = (
            propose_defer(args.job, args.attempt, args.proposal, registry_path=args.registry)
            if args.command == "propose"
            else apply_defer(args.job, args.proposal, args.sha256, registry_path=args.registry)
        )
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except Exception as error:
        print(json.dumps({"status": "DEFER_REFUSED", "error_class": type(error).__name__, "detail": str(error)}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
