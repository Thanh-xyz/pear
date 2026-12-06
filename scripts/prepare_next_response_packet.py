"""Prepare the next bounded packet offline. There is no live execution option."""
import argparse
import json
from pathlib import Path

from src.response_budget_next import prepare_next_packet, write_next_packet


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "prior-manifest", "prior-contract", "profile", "responses-dir",
                 "previous-run", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--per-source", type=int, default=8)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    packet = prepare_next_packet(args.data, args.prior_manifest, args.prior_contract,
        args.profile, args.responses_dir, args.previous_run, args.output_dir,
        per_source=args.per_source, seed=args.seed)
    write_next_packet(packet, args.output_dir)
    print(json.dumps({k: packet[k] for k in ("status", "summary", "total_generation_cap",
                     "total_native_http_cap", "total_http_cap", "total_output_token_cap",
                     "total_modeled_reserve_ceiling_usd")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
