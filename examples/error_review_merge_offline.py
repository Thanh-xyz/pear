"""Synthetic-only multi-submission comparison; no API or actual human review.

Run: .venv/bin/python -m examples.error_review_merge_offline --out <new-directory>
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import pandas as pd

from eval.error_review import build_review_packet, export_review_packet, load_review_packet
from eval.error_review_merge import merge_reviews


def run_example(out: Path) -> dict:
    reference = build_review_packet([
        {"id": f"{i:04}", "question": r"Ví dụ tổng hợp $x^2 + \alpha ≠ 0$",
         "source": "synthetic", "split": "fixture", "group_id": f"g{i}",
         "predicted_tier": 0 if i <= 2 else 2, "label": 2 if i <= 2 else 0}
        for i in range(1, 5)
    ])
    submissions = []
    for submission_id, reviewer in [("sim-a", "synthetic-A"), ("sim-b", "synthetic-B")]:
        edited = copy.deepcopy(reference)
        cases = {case["id"]: case for case in edited["cases"]}
        cases["0002"].update(review_status="reviewed", reviewer=reviewer,
                             comment="Identical simulated comment; not a math verdict.")
        cases["0003"].update(review_status="reviewed", reviewer=reviewer,
                             comment=f"Different simulated comment: {submission_id}")
        if submission_id == "sim-a":
            cases["0004"]["comment"] = "Draft: reviewed? No explicit review; reviewer missing."
        else:
            cases["0004"].update(review_status="reviewed", reviewer=reviewer,
                                 comment="Simulated review only.")
        submissions.append((submission_id, edited))

    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    export_review_packet(reference, out / "reference.jsonl")
    loaded_submissions = []
    for submission_id, edited in submissions:
        path = export_review_packet(edited, out / f"{submission_id}.jsonl")
        # The explicit ID is supplied separately, not derived from this filename.
        loaded_submissions.append((submission_id, load_review_packet(path)))
    result = merge_reviews(load_review_packet(out / "reference.jsonl"), loaded_submissions)
    summary = {"synthetic_only": True, **{
        key: value for key, value in result.items() if not isinstance(value, pd.DataFrame)
    }}
    for name in ("reviews", "by_case", "conflicts"):
        with (out / f"{name}.jsonl").open("x", encoding="utf-8") as handle:
            handle.write(result[name].to_json(orient="records", lines=True, force_ascii=False))
    with (out / "summary.json").open("x", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run_example(args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
