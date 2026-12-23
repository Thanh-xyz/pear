"""Synthetic round-trip only; no human scores, model calls or new metrics."""
from copy import deepcopy
import argparse
import json
from pathlib import Path

from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_review_packet import agreement_records, build_tutor_review_packet
from eval.tutor_blind_review import (
    build_blind_review, export_blind_mapping, export_blind_sheet, import_blind_ratings,
)


def run_example(output_dir: Path | None = None) -> dict:
    packet = build_tutor_review_packet([
        {"config": config, "id": "001", "mode": mode,
         "question": "Tính 2 + 3?", "response": "Gợi ý: đếm thêm ba." if mode == "hint"
         else "2 + 3 = 5."}
        for config in ("synthetic-A", "synthetic-B") for mode in ("hint", "full")
    ], rubric_version="week05-v1")
    sheet, mapping = build_blind_review(packet, seed=242)
    if output_dir is not None:
        # Different directories make the audience boundary explicit. Each export
        # is exclusive-create, not an atomic two-file transaction.
        public, private = output_dir / "reviewer", output_dir / "private"
        public.mkdir(parents=True, exist_ok=True)
        private.mkdir(parents=True, exist_ok=True)
        export_blind_sheet(packet, mapping, public / "sheet.json")
        export_blind_mapping(packet, mapping, private / "mapping.json")
    returned = deepcopy(sheet[::-1])
    for row in returned:
        row.update(review_status="reviewed", reviewer_kind="fixture",
                   reviewer="synthetic-only", scores=dict.fromkeys(RUBRIC_CRITERIA, 3))
    ratings = import_blind_ratings(packet, mapping, returned, reviewer_kind="fixture",
                                   reference_mapping=deepcopy(mapping))
    counts = {config: len(agreement_records(packet, [r for r in ratings if r["config"] == config],
                                          config=config, reviewer_kind="fixture"))
              for config in ("synthetic-A", "synthetic-B")}
    return {"fixture_only": True, "n_rows": len(ratings), "records_by_config": counts,
            "packet_hash": packet["packet_hash"], "human_judge_agreement": None}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    print(json.dumps(run_example(parser.parse_args().output_dir), ensure_ascii=False))
