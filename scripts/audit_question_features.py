"""Offline train70 text-feature audit; never overwrite an existing directory."""
import argparse
import json
from pathlib import Path

from src.features import build_question_feature_audit


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--audit-sha256", required=True)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    if args.output_dir and args.output_dir.exists():
        raise ValueError("Refusing to overwrite feature output directory")
    audit, tables = build_question_feature_audit(args.audit, args.audit_sha256)
    text = json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=False)
        (args.output_dir / "audit.json").write_text(text)
        for name, table in tables.items():
            table.to_csv(args.output_dir / (name + ".csv"), index=False)
        print(json.dumps(dict(status=audit["status"], scope_rows=audit["scope_rows"],
                              feature_spec_sha256=audit["feature_spec_sha256"])))
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
