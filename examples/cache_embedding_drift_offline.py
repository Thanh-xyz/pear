"""Deterministic same-dimension encoder drift, through the real SemanticCache.

Run: .venv/bin/python -m examples.cache_embedding_drift_offline
No model, network, learned encoder or threshold selection.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from src.cache import SemanticCache


THETA = 0.95  # Fixed demonstration constant, not a deployment recommendation.
# Column-vector convention: new_encoder(text) = ROTATION @ old_encoder(text).
ROTATION = ((0.0, -1.0), (1.0, 0.0))  # Predeclared +90 degree orthogonal rotation.
ENTRIES = (
    ("sum", "Tính tổng 1 và 2", "3"),
    ("product", "Tính tích 1 và 2", "2"),
)
QUERIES = (
    ("sum_paraphrase", "Cộng 1 với 2"),
    ("product_paraphrase", "Nhân 1 với 2"),
)
# Relevance is external to both encoders; never inferred from a cosine or answer.
ORACLE = {"sum_paraphrase": "sum", "product_paraphrase": "product"}
VECTORS = {
    "Tính tổng 1 và 2": (1.0, 0.0),
    "Tính tích 1 và 2": (0.0, 1.0),
    "Cộng 1 với 2": (1.0, 0.1),
    "Nhân 1 với 2": (-0.1, 1.0),
}
SCENARIOS = (
    ("baseline", False, False),
    ("query_only_rotated", False, True),
    ("both_rotated", True, True),
)


def encode(text: str, *, rotated: bool = False) -> np.ndarray:
    """Synthetic lookup encoder; has no access to oracle relevance IDs."""
    vector = np.asarray(VECTORS[text], dtype=np.float64)
    return np.asarray(ROTATION) @ vector if rotated else vector


def build_cache(*, rotate_entries: bool, rotate_queries: bool) -> SemanticCache:
    cache = SemanticCache(
        threshold=THETA, require_same_numbers=True,
        encoder=lambda text: encode(text, rotated=rotate_queries),
    )
    for entry_id, question, answer in ENTRIES:
        cache.put(question, answer, "local",
                  embedding=encode(question, rotated=rotate_entries),
                  metadata={"entry_id": entry_id})
    return cache


def run_example() -> dict:
    rows, observations, exact_controls = [], [], []
    for scenario, rotate_entries, rotate_queries in SCENARIOS:
        cache = build_cache(rotate_entries=rotate_entries, rotate_queries=rotate_queries)
        counts = {"correct_entry_hits": 0, "wrong_entry_hits": 0, "misses": 0}
        for query_id, question in QUERIES:
            result = cache.get(question)
            returned = result.entry.metadata["entry_id"] if result.entry else None
            outcome = ("misses" if not result.hit else "correct_entry_hits"
                       if returned == ORACLE[query_id] else "wrong_entry_hits")
            counts[outcome] += 1
            observations.append({
                "scenario": scenario, "query_id": query_id,
                "oracle_entry_id": ORACLE[query_id], "returned_entry_id": returned,
                "outcome": outcome, "match_type": result.match_type,
                "similarity": result.similarity,
                "rejected_number_mismatch": result.rejected_number_mismatch,
            })
        hits = counts["correct_entry_hits"] + counts["wrong_entry_hits"]
        rows.append({
            "scenario": scenario, "dimension": 2, "theta": cache.threshold,
            "require_same_numbers": cache.require_same_numbers,
            "cache_size": len(cache), "total_queries": len(QUERIES), **counts,
            "evaluated_hits": hits, "correct_hit_precision_denominator": hits,
            "correct_hit_precision": counts["correct_entry_hits"] / hits if hits else None,
        })
        # Separate exact controls: not part of semantic counts or denominators.
        for entry_id, question, _ in ENTRIES:
            result = cache.get(question)
            exact_controls.append({
                "scenario": scenario, "oracle_entry_id": entry_id,
                "returned_entry_id": result.entry.metadata["entry_id"] if result.entry else None,
                "hit": result.hit, "match_type": result.match_type,
            })
    return {
        "synthetic": True, "rotation": ROTATION, "rows": rows,
        "observations": observations, "exact_controls": exact_controls,
        "semantic_denominator_per_scenario": len(QUERIES),
        "exact_denominator_per_scenario": len(ENTRIES),
        "precision_definition": "correct_entry_hits / evaluated_hits; null if no hits",
        "encoder_revision_validation_implemented": False,
    }


def main() -> None:
    report = run_example()
    print(pd.DataFrame(report["rows"]).to_string(index=False, na_rep="null"))
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
