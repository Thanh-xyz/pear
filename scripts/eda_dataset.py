"""Offline dataset structure summary; optional exclusive artifact export."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.eda import structure_figures, structure_summary
from src.labeling import load_dataset


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, help="New directory; never overwrite existing files")
    parser.add_argument("--figures", action="store_true", help="Export three PNGs (requires --output-dir)")
    args = parser.parse_args(argv)
    if args.figures and not args.output_dir:
        parser.error("--figures requires --output-dir")
    if args.output_dir and args.output_dir.exists():
        raise ValueError("Refusing to overwrite existing EDA output directory")
    frame, identity = load_dataset(args.data)
    summary = structure_summary(frame, identity)
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=False)
        (args.output_dir / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        if args.figures:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            for name, figure in structure_figures(frame).items():
                figure.savefig(args.output_dir / f"{name}.png", dpi=150, facecolor="white")
                plt.close(figure)
    print(json.dumps(summary, ensure_ascii=False, allow_nan=False))
    return 2 if summary["structural_finding_records"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
