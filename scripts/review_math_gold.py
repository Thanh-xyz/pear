"""Create a fresh question-only DATA-05 batch; no inference or source grading.

python -m scripts.review_math_gold --input VERSION/dataset.jsonl --out NEW.jsonl --seed 2026113005
"""
import argparse
from pathlib import Path

import pandas as pd

from src.math_gold_review import records_jsonl, select_math_gold_sample


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--split-offset", type=int, choices=(0, 1, 2), default=0,
                        help="Explicit cyclic split schedule, chosen before viewing questions/gold")
    parser.add_argument("--exclude-id", action="append", default=[])
    args = parser.parse_args(argv)
    frame = pd.read_json(args.input, lines=True, dtype=False)
    sample = select_math_gold_sample(frame, seed=args.seed, excluded_ids=args.exclude_id,
                                     split_offset=args.split_offset)
    with args.out.open("x", encoding="utf-8") as output:
        output.write(records_jsonl(sample))
    print(f"Saved {len(sample)} question-only rows; all not_reviewed. No gold grading performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
