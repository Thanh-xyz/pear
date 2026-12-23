"""Synthetic-only packet preparation demo; no API, real responses or label edits.

Run: .venv/bin/python -m examples.error_review_offline --out <new-directory>
The reviewer entry below is a simulated fixture, NOT an actual human review.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

from eval.error_review import build_review_packet, export_review_packet, load_review_packet, validate_reviews


def run_example(out: Path) -> dict:
    rows = [
        {"id": "0001", "question": r"Tính $x^2 + \alpha$ — ví dụ tổng hợp",
         "source": "synthetic", "split": "fixture", "group_id": "g01",
         "predicted_tier": 0, "label": 2},
        {"id": "0002", "question": "Ví dụ tổng hợp: 1 + 1?",
         "source": "synthetic", "split": "fixture", "group_id": "g02",
         "predicted_tier": 2, "label": 0},
    ]
    packet = build_review_packet(rows)
    out.mkdir(parents=True, exist_ok=True)
    for suffix in ("jsonl", "csv"):
        path = export_review_packet(packet, out / f"packet.{suffix}")
        assert load_review_packet(path) == packet
    edited = copy.deepcopy(packet)
    edited["cases"][0].update(review_status="reviewed", reviewer="synthetic-reviewer",
                               comment="Simulated entry only; no label decision applied.")
    export_review_packet(edited, out / "simulated-review.jsonl")
    return {"synthetic_only": True, "packet_hash": packet["packet_hash"],
            "metadata": packet["metadata"], "simulated_review": validate_reviews(packet, edited)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run_example(args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
