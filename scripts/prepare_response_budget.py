"""Produce an offline expansion packet; there is no live execution option."""
import argparse
import json
from pathlib import Path

from src.response_budget import prepare_packet


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "prior-manifest", "prior-contract", "profile", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--per-source", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    if args.output.exists():
        raise ValueError("Output exists; do not overwrite an existing packet")
    packet = prepare_packet(args.data, args.prior_manifest, args.prior_contract, args.profile,
                            per_source=args.per_source, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(packet, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({k: packet[k] for k in ("status", "summary", "total_native_http_cap", "total_generation_cap", "total_modeled_reserve_ceiling_usd")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
