"""Run a synthetic grading contract audit, without models or data corrections."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path

from src.grader_audit import audit_cases, audit_figure, load_cases


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--before-results", type=Path)
    parser.add_argument("--output-dir", type=Path, help="Exclusive new directory; never overwrite")
    parser.add_argument("--figure", action="store_true")
    args = parser.parse_args(argv)
    if args.figure and not (args.output_dir and args.before_results):
        parser.error("--figure requires --output-dir and --before-results")
    if args.output_dir and args.output_dir.exists():
        raise ValueError("Refusing to overwrite audit output")
    cases = load_cases(args.cases)
    before = json.loads(args.before_results.read_text()) if args.before_results else None
    details, summary, findings = audit_cases(cases, before)
    grader_path = Path(__file__).resolve().parents[1] / "src/answer_extract.py"
    summary.update(cases_sha256=sha256(args.cases.read_bytes()).hexdigest(),
                   grader_sha256=sha256(grader_path.read_bytes()).hexdigest(),
                   before_results_sha256=(sha256(args.before_results.read_bytes()).hexdigest() if args.before_results else None))
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=False)
        (args.output_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False)+"\n")
        (args.output_dir / "details.jsonl").write_text(details.to_json(orient="records", lines=True, force_ascii=False))
        (args.output_dir / "findings.json").write_text(json.dumps(findings, ensure_ascii=False, indent=2)+"\n")
        if args.figure:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig = audit_figure(details)
            fig.savefig(args.output_dir / "grader-contract.png", dpi=150, facecolor="white")
            plt.close(fig)
    print(json.dumps(summary, ensure_ascii=False, allow_nan=False))
    return 0 if summary["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
