"""Sweep an explicit cosine grid offline on confirmed train pairs; never select theta.

Use the original AP10001 packet as --reference and a reviewed copy as --reviewed.
--embeddings is one JSON object keyed by pair_id, each value containing content_hash,
base_embedding and query_embedding. Each normalized cache key must have one consistent
float32 base vector. The reference fixes cache insertion order, even if the reviewer
reordered cases. Hashes bind inputs, not reviewer authenticity.
The new output directory contains a JSON table (undefined rates are null) and manifest.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.cache_eval import (
    EVALUATION_PROTOCOL, METRIC_DEFINITIONS, _reject_json_constant,
    _unique_json_object, evaluate_cache_thresholds,
)
from eval.cache_pair_review import to_cache_eval_pairs
from src.cache import normalize_math_text


def _read_object(path: Path) -> tuple[dict, str]:
    # Parse and hash the same snapshot, including review fields and whitespace.
    raw = path.read_bytes()
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_object,
                     parse_constant=_reject_json_constant)
    if not isinstance(obj, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return obj, sha256(raw).hexdigest()


def _encode(value) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def run(reference: Path, reviewed: Path, embeddings: Path, thresholds: list[float],
        output_dir: Path) -> dict:
    original, reference_hash = _read_object(reference)
    edited, reviewed_hash = _read_object(reviewed)
    vectors, sidecar_hash = _read_object(embeddings)
    if not all(isinstance(entry, dict) for entry in vectors.values()):
        raise ValueError("Each embedding entry must be an object")

    # The adapter calls validate_pair_reviews and enforces exact IDs and confirmation.
    reviewed_pairs = to_cache_eval_pairs(original, edited, vectors)
    if any(case["split"] != "train" for case in original["cases"]):
        raise ValueError("Only train pairs are allowed")
    if any(case["review_status"] != "not_reviewed" for case in original["cases"]):
        raise ValueError("Expected an unreviewed reference packet")
    # Review validation matches by ID, but equal cosine scores can be resolved by
    # insertion order. A reviewer sorting the sheet must not change the metrics.
    by_id = {case["pair_id"]: pair for case, pair in zip(edited["cases"], reviewed_pairs, strict=True)}
    pairs = [by_id[case["pair_id"]] for case in original["cases"]]
    # The shared cache keeps only the first vector for each normalized base.
    # Reject conflicts rather than let packet order decide which vector is used.
    bases = {}
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        for pair in pairs:
            key = normalize_math_text(pair.base_question)
            if not np.array_equal(bases.setdefault(key, pair.base_embedding), pair.base_embedding):
                raise ValueError("Conflicting embeddings for the same normalized cache base")
            # Finite components alone do not imply a usable float32 cosine norm.
            for vector in (pair.base_embedding, pair.query_embedding):
                norm = np.linalg.norm(vector)
                if not np.isfinite(norm) or norm == 0:
                    raise ValueError("Embedding norm must be finite and nonzero")

    guards = [True, False]
    rows = evaluate_cache_thresholds(pairs, thresholds=thresholds,
                                     require_same_numbers_options=guards)
    table = _encode(rows)
    manifest = {
        "schema_version": 1, "split": "train", "evaluation_protocol": EVALUATION_PROTOCOL,
        "reference_sha256": reference_hash, "reviewed_sha256": reviewed_hash,
        "embeddings_sha256": sidecar_hash, "packet_hash": original["packet_hash"],
        "reviewed_packet_hash": edited["packet_hash"],
        "pair_order": "reference", "pair_count": len(pairs), "unique_normalized_bases": len(bases),
        "embedding_dim": pairs[0].base_embedding.size,
        "thresholds": thresholds,
        "thresholds_sha256": sha256(json.dumps(thresholds, separators=(",", ":")).encode()).hexdigest(),
        "require_same_numbers_options": guards,
        "metric_definitions": {**METRIC_DEFINITIONS,
                               "true_hit_rate": "tp / n_paraphrase; null if no paraphrases",
                               "false_hit_rate": "fp / n_adversarial; null if no number changes"},
        "table": "thresholds.json", "table_sha256": sha256(table).hexdigest(),
        "row_count": len(rows),
    }
    metadata = _encode(manifest)
    output_dir.mkdir(parents=True, exist_ok=False)
    with (output_dir / manifest["table"]).open("xb") as stream:
        stream.write(table)
    with (output_dir / "manifest.json").open("xb") as stream:
        stream.write(metadata)
    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "reviewed", "embeddings", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--thresholds", required=True,
                        help="Comma-separated cosine thresholds in [0,1], in evaluation order")
    args = parser.parse_args(argv)
    try:
        grid = [float(token) for token in args.thresholds.split(",")]
        manifest = run(args.reference, args.reviewed, args.embeddings, grid, args.output_dir)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(manifest, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
