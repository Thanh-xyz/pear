"""Offline provenance wiring only: synthetic reviews and hand-authored vectors."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from eval.cache_eval import evaluate_cache_thresholds
from eval.cache_pair_review import (
    build_pair_packet, export_pair_packet, load_pair_packet,
    to_cache_eval_pairs, validate_pair_reviews,
)

# A fixed illustrative probe, NOT a deployment setting or threshold selection.
DEMO_THETA = 0.95


def build_fixture():
    """Return independent source, trusted reference, simulated review and vectors."""
    base = r"Tính $12 + \frac{6}{2}$."
    source = pd.DataFrame([
        {"pair_id": "001", "query_question": r"Giá trị $12 + \frac{6}{2}$ là gì?",
         "proposed_label": "paraphrase"},
        {"pair_id": "002", "query_question": r"Tính $13 + \frac{6}{2}$.",
         "proposed_label": "number_changed"},
    ])
    source["base_id"] = "0007"
    source["base_question"] = base
    source["source"] = "synthetic_fixture_AP149"
    source["split"] = "offline_demo"
    source["provenance"] = [
        {"generator": "hand_authored_AP149", "review_kind": "simulated_not_human",
         "embedding_kind": "hand_authored_not_encoder"} for _ in range(len(source))
    ]
    reference = build_pair_packet(source)
    reviewed = deepcopy(reference)
    for case in reviewed["cases"]:
        case.update(review_status="confirmed", confirmed_label=case["proposed_label"],
                    reviewer="synthetic_fixture_AP149_not_human",
                    comment="Simulated fixture decision only; not human adjudication.")
    embeddings = {
        case["pair_id"]: {"content_hash": case["content_hash"],
                          "base_embedding": [1.0, 0.0],
                          "query_embedding": [1.0, 0.0]}
        for case in reference["cases"]
    }
    return source, reference, reviewed, embeddings


def evaluate_reviewed(reference, reviewed, embeddings, *, guards=(True, False)):
    """The only evaluator entry in this example; conversion must succeed first.

    The trusted reference must be retained separately by the caller. Integrity
    checks do not authenticate reviewers or prove vectors came from an encoder.
    """
    validate_pair_reviews(reference, reviewed)
    pairs = to_cache_eval_pairs(reference, reviewed, embeddings)
    return evaluate_cache_thresholds(
        pairs, thresholds=(DEMO_THETA,), require_same_numbers_options=guards)


def invalid_fixture(reference, reviewed, embeddings, scenario):
    """Copy inputs for explicit fail-closed demonstrations; never repair hashes."""
    edited, vectors = deepcopy(reviewed), deepcopy(embeddings)
    first = edited["cases"][0]
    if scenario == "unreviewed":
        edited = deepcopy(reference)
    elif scenario == "rejected":
        first.update(review_status="rejected", confirmed_label=None)
    elif scenario == "stale_content_hash":
        first["query_question"] += " Nội dung bị thay."
    elif scenario == "stale_embedding_hash":
        vectors["001"]["content_hash"] = "stale"
    elif scenario == "swapped_embedding_pair_id":
        vectors["001"], vectors["002"] = vectors["002"], vectors["001"]
    else:
        raise ValueError("Unknown invalid fixture scenario")
    return edited, vectors


def run_example(output_dir):
    """Persist provenance sidecars in an explicit directory; refuse overwrite."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    source, reference, reviewed, embeddings = build_fixture()
    before = deepcopy((source.to_dict("records"), reference, reviewed, embeddings))
    reference_path = export_pair_packet(reference, output_dir / "reference_packet.json")
    review_path = export_pair_packet(reviewed, output_dir / "synthetic_review_packet.json")
    trusted = load_pair_packet(reference_path)
    decisions = load_pair_packet(review_path)
    metrics = evaluate_reviewed(trusted, decisions, embeddings)
    blocked = {}
    for scenario in ("unreviewed", "rejected", "stale_content_hash",
                     "stale_embedding_hash", "swapped_embedding_pair_id"):
        edited, vectors = invalid_fixture(trusted, decisions, embeddings, scenario)
        try:
            evaluate_reviewed(trusted, edited, vectors)
        except ValueError as exc:
            blocked[scenario] = str(exc)
        else:
            raise AssertionError(f"Unsafe fixture reached evaluator: {scenario}")
    if before != (source.to_dict("records"), reference, reviewed, embeddings):
        raise AssertionError("Pipeline mutated fixture inputs")
    result = {
        "scope": "week05:56_offline_provenance_wiring_not_real_review_or_threshold_selection",
        "pair_count": len(reference["cases"]), "packet_hash": reference["packet_hash"],
        "review_kind": "simulated_not_human", "inputs_unchanged": True,
        "embeddings": embeddings, "metrics": metrics, "blocked": blocked,
        "hand_expectations": {
            "guard_on": {"correct_entry_hits": 1, "false_hits": 0,
                         "correct_hit_precision": 1.0, "false_hit_rate": 0.0},
            "guard_off": {"correct_entry_hits": 1, "false_hits": 1,
                          "correct_hit_precision": 0.5, "false_hit_rate": 1.0}},
        "latency_scope": "local lookup only; no encoder/API/end-to-end measurement",
    }
    with (output_dir / "results.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(run_example(args.output_dir), ensure_ascii=False,
                     indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
