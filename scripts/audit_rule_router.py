"""Replay frozen R1 rules on the pinned train70 development scope; no inference."""
import argparse
import json
from pathlib import Path

from src.rule_routing import build_rule_development


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--audit-sha256", required=True)
    parser.add_argument("--measure-overhead", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    if args.output_dir and args.output_dir.exists():
        raise ValueError("Refusing to overwrite R1 development evidence")
    report, tables = build_rule_development(args.audit, args.audit_sha256,
                                           measure_overhead=args.measure_overhead)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=False)
        (args.output_dir / "audit.json").write_text(text)
        for name, table in tables.items():
            table.to_csv(args.output_dir / (name + ".csv"), index=False)
        print(json.dumps(dict(status=report["status"], scope_rows=report["scope_rows"],
                              measurement_enabled=args.measure_overhead)))
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
