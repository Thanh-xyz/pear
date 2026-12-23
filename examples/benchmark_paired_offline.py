"""Synthetic demonstration only: no benchmark, dataset or network access."""
import argparse
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.benchmark_paired import compare_paired_benchmarks


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    left = [{"id": str(i), "group": group, "correct": False, "cost_usd": .02}
            for i, group in enumerate(["problem-a", "problem-a", "problem-b", "problem-c"])]
    right = [dict(row, correct=(row["group"] == "problem-a"), cost_usd=.01) for row in left]
    result = compare_paired_benchmarks(left, right, n_bootstrap=512, seed=42)
    result["warning"] = "SYNTHETIC ONLY — not a real benchmark or acceptance evidence"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in (("comparison.json", result), ("manifest.json", result["manifest"])):
        (args.output_dir / name).write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n",
                                          encoding="utf-8")


if __name__ == "__main__":
    main()
