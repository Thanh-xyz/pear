"""Verify pinned real grading gaps and derive a fresh evaluation snapshot offline."""
import argparse
import json
from pathlib import Path

from src.grader_followup import (audit_followup, digest, load_gap_cases,
                                migrate_sources, write_json)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output_dir.exists():
        raise ValueError("Refusing to overwrite followup output")
    root = Path(__file__).resolve().parents[1]
    cases = load_gap_cases(args.cases, root=root)
    details, manifest = migrate_sources(args.manifest, args.output_dir / "derived")
    compared, summary = audit_followup(cases, details)
    summary.update(cases_sha256=digest(args.cases), input_manifest_sha256=digest(args.manifest),
                   derived_manifest=str(manifest.resolve()), derived_manifest_sha256=digest(manifest))
    write_json(args.output_dir / "summary.json", summary)
    details.to_json(args.output_dir / "regrade-details.jsonl", orient="records", lines=True, force_ascii=False)
    compared.to_json(args.output_dir / "gap-details.jsonl", orient="records", lines=True, force_ascii=False)
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
