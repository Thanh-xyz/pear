"""Synthetic-only evidence export. No API, ledger, labels or human review."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from eval.nonmonotonic_review import build_review_packet, export_review_packet, load_review_packet


def run_example(out: Path) -> dict:
    rows = [
        {"id": "0001", "source": "synthetic", "question": r"Tính $x^2+\alpha$ — ≠ 0",
         "correct_local": True, "correct_flash": False, "correct_pro": False},
        {"id": "0002", "source": "synthetic", "question": "Ví dụ tổng hợp",
         "correct_local": None, "correct_flash": True, "correct_pro": False},
        {"id": "0003", "question": "Nguồn thiếu; correctness chưa biết",
         "correct_local": True, "correct_pro": None},
    ]
    packet = build_review_packet(rows)
    out.mkdir(parents=True, exist_ok=True)
    path = export_review_packet(packet, out / "nonmonotonic-packet.json")
    assert load_review_packet(path) == packet
    return {"synthetic_only": True, "n_cases": len(packet["cases"]),
            "packet_hash": packet["packet_hash"], "summary": packet["summary"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    print(json.dumps(run_example(parser.parse_args().out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
