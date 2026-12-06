"""Produce local-reference token evidence from explicit offline snapshot/tooling."""
import argparse
import json
from pathlib import Path

from src.quota_token_evidence import build_reference_counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--tooling", required=True)
    parser.add_argument("--proposal-audit", required=True)
    parser.add_argument("--render-date", required=True)
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    report = build_reference_counts(args.packet, args.snapshot, args.tooling,
                                    proposal_audit=args.proposal_audit, render_date=args.render_date)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output:
        with Path(args.output).open("x", encoding="utf-8") as stream:
            stream.write(text)
        print(json.dumps({"status": report["status"], "output": args.output,
                          "packet32": report["packet32"], "proposal28": report["proposal28"]}))
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
