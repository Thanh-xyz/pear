"""Offline semantic-negative controls using the production SemanticCache.

Run with ``.venv/bin/python -m examples.cache_same_numbers_semantics_offline``.
Vectors and threshold are predeclared demonstration constants, not fitted.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.cache import SemanticCache, extract_number_signature


THETA = 0.95


def canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def fixture_cases() -> dict:
    """Return fresh handwritten data; oracle IDs are independent of vectors/answers."""
    return {
        "version": "same-numbers-semantics-v1",
        "threshold": THETA,
        "entries": [
            {"entry_id": "sum", "text": "Tính tổng 3 và 8", "vector": [1, 0, 0, 0]},
            {"entry_id": "less", "text": "So sánh 3 nhỏ hơn 8", "vector": [0, 1, 0, 0]},
            {"entry_id": "predicate", "text": "Xét mệnh đề 3 chia hết cho 8", "vector": [0, 0, 1, 0]},
        ],
        "queries": [
            {"query_id": "paraphrase", "kind": "paraphrase", "base_entry_id": "sum",
             "text": "Cộng 3 với 8", "vector": [1, 0, 0, 0.1], "relevant_entry_ids": ["sum"]},
            {"query_id": "operator", "kind": "operator_change", "base_entry_id": "sum",
             "text": "Tính tích 3 và 8", "vector": [1, 0, 0, 0.1], "relevant_entry_ids": []},
            {"query_id": "relation", "kind": "relation_reversal", "base_entry_id": "less",
             "text": "So sánh 3 lớn hơn 8", "vector": [0, 1, 0, 0.1], "relevant_entry_ids": []},
            {"query_id": "negation", "kind": "negation", "base_entry_id": "predicate",
             "text": "Xét mệnh đề 3 không chia hết cho 8", "vector": [0, 0, 1, 0.1], "relevant_entry_ids": []},
            {"query_id": "low_similarity", "kind": "relevant_miss_control", "base_entry_id": "sum",
             "text": "Cho biết kết quả phép cộng 3 với 8", "vector": [0, 0, 0, 1], "relevant_entry_ids": ["sum"]},
            {"query_id": "changed_number", "kind": "number_control", "base_entry_id": "sum",
             "text": "Cộng 3 với 9", "vector": [1, 0, 0, 0.1], "relevant_entry_ids": []},
        ],
    }


def run_example(fixture: dict | None = None) -> dict:
    # Work only on a JSON-detached copy. This also exercises fixture round-trip.
    source = fixture_cases() if fixture is None else fixture
    original = canonical_json(source)
    loaded = json.loads(original)
    fixture_hash = sha256(original.encode("utf-8")).hexdigest()
    vectors = {row["text"]: row["vector"]
               for row in loaded["entries"] + loaded["queries"]}

    def encode(text: str) -> np.ndarray:
        # No relevance IDs, answers, model loading or network access.
        return np.array(vectors[text], dtype=np.float64, copy=True)

    rows, observations, exact_controls = [], [], []
    for guard in (False, True):
        cache = SemanticCache(threshold=loaded["threshold"],
                              require_same_numbers=guard, encoder=encode)
        for entry in loaded["entries"]:
            # Deliberately identical opaque payloads: answers cannot be an oracle.
            cache.put(entry["text"], "opaque synthetic payload", "local",
                      metadata={"entry_id": entry["entry_id"]})
        counts = {"correct_entry_hits": 0, "wrong_entry_hits": 0, "misses": 0}
        for query in loaded["queries"]:
            result = cache.get(query["text"])
            returned = result.entry.metadata["entry_id"] if result.entry else None
            relevant = set(query["relevant_entry_ids"])
            outcome = ("misses" if not result.hit else "correct_entry_hits"
                       if returned in relevant else "wrong_entry_hits")
            counts[outcome] += 1
            observations.append({
                "require_same_numbers": guard, "query_id": query["query_id"],
                "kind": query["kind"], "relevant_entry_ids": sorted(relevant),
                "returned_entry_id": returned, "outcome": outcome,
                "match_type": result.match_type, "similarity": result.similarity,
                "number_signature": list(extract_number_signature(query["text"])),
                "rejected_number_mismatch": result.rejected_number_mismatch,
            })
        hits = counts["correct_entry_hits"] + counts["wrong_entry_hits"]
        rows.append({"require_same_numbers": guard, "threshold": cache.threshold,
                     "total_queries": len(loaded["queries"]), **counts,
                     "precision_numerator": counts["correct_entry_hits"],
                     "precision_denominator": hits,
                     "correct_hit_precision": counts["correct_entry_hits"] / hits if hits else None})
        for entry in loaded["entries"]:
            # Exact keys collapse whitespace only, preserving letter/symbol case.
            result = cache.get("  " + entry["text"].replace(" ", "  \t") + "\n")
            exact_controls.append({
                "require_same_numbers": guard, "expected_entry_id": entry["entry_id"],
                "returned_entry_id": result.entry.metadata["entry_id"] if result.entry else None,
                "hit": result.hit, "match_type": result.match_type,
            })
    if canonical_json(source) != original:
        raise AssertionError("Input fixture was mutated")
    return {"synthetic": True, "fixture_sha256": fixture_hash,
            "fixture_hash_rule": "SHA-256 of UTF-8 canonical JSON, no final newline",
            "fixture_json_round_trip": loaded == source,
            "fixture_unchanged": True, "threshold_fitted": False,
            "rows": rows, "observations": observations, "exact_controls": exact_controls,
            "exact_denominator_per_guard": len(loaded["entries"]),
            "precision_definition": "correct_entry_hits / all semantic hits; null for no hits",
            "provider_usage": None, "provider_cost": None}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    fixture = fixture_cases()
    report = run_example(fixture)
    if args.output_dir is not None:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "fixture.json").write_text(canonical_json(fixture), encoding="utf-8")
        (args.output_dir / "results.json").write_text(canonical_json(report) + "\n", encoding="utf-8")
        for key in ("rows", "observations", "exact_controls"):
            pd.DataFrame(report[key]).to_csv(args.output_dir / f"{key}.csv", index=False)
    print(pd.DataFrame(report["rows"]).to_string(index=False))
    print("Exact controls (excluded from semantic denominators):")
    print(pd.DataFrame(report["exact_controls"]).to_string(index=False))


if __name__ == "__main__":
    main()
