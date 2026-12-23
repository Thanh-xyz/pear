"""AP347: synthetic/not_reviewed ties; public cache API, no model or network.

Run: .venv/bin/python -m examples.cache_tied_candidates_offline --output-dir PATH
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.cache import SemanticCache, extract_number_signature


THRESHOLDS = (0.90, 0.95, 1.0)  # Demonstration grid, not deployment tuning.


def canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def fixture_cases() -> dict:
    """Oracle answer is locked before replay, never inferred from the winner."""
    good = {"id": "sum", "text": "Tính tổng 3 và 8", "answer": "11",
            "vector": [1.0, 0.0]}
    bad = {"id": "product", "text": "Tính tích 3 và 8", "answer": "24",
           "vector": [1.0, 0.0]}
    consistent = {"id": "sum_again", "text": "Lấy 3 cộng 8", "answer": "11",
                  "vector": [1.0, 0.0]}
    return {"version": "tied-candidates-v1", "synthetic": True,
            "review_status": "not_reviewed", "thresholds": list(THRESHOLDS),
            "query": {"text": "Cộng 3 với 8", "vector": [1.0, 0.0],
                      "reference_answer": "11"},
            "cases": [
                {"id": "conflicting_tie", "entries": [good, bad]},
                {"id": "consistent_tie", "entries": [good, consistent]},
                {"id": "unique_maximum", "entries": [good, {**bad, "vector": [0.96, 0.28]}]},
            ]}


def reference_abstain(entries: list[dict], query: dict, threshold: float) -> dict:
    """EXAMPLE ONLY: exact float32 score ties among number-compatible candidates.

    No gold answer is consulted. Compare literal answer strings, not semantic
    equivalence. No epsilon/near-tie claim: identical axis vectors ensure exact
    ties in this fixture. This is NOT a replacement for SemanticCache.get.
    """
    def unit(vector):
        value = np.asarray(vector, dtype=np.float64)
        value = value / np.linalg.norm(value)
        return value.astype(np.float32)

    q = unit(query["vector"])
    signature = extract_number_signature(query["text"])
    eligible = [(entry, float(unit(entry["vector"]) @ q)) for entry in entries
                if extract_number_signature(entry["text"]) == signature]
    eligible = [(entry, score) for entry, score in eligible
                if score >= threshold - 1e-12]
    if not eligible:
        return {"answer": None, "decision": "miss", "top_ids": [], "similarity": None}
    maximum = max(score for _, score in eligible)
    top = [entry for entry, score in eligible if score == maximum]
    answers = {entry["answer"] for entry in top}
    conflict = len(answers) > 1
    return {"answer": None if conflict else next(iter(answers)),
            "decision": "abstain_conflict" if conflict else "answer",
            "top_ids": sorted(entry["id"] for entry in top), "similarity": maximum}


def run_example() -> dict:
    fixture = fixture_cases()
    query = fixture["query"]
    observations = []
    for case in fixture["cases"]:
        for theta in fixture["thresholds"]:
            for insertion in permutations(case["entries"]):
                cache = SemanticCache(threshold=theta, require_same_numbers=True)
                for entry in insertion:
                    cache.put(entry["text"], entry["answer"], "local",
                              embedding=entry["vector"], metadata={"id": entry["id"]})
                result = cache.get(query["text"], embedding=query["vector"])
                reference = reference_abstain(list(insertion), query, theta)
                answer = result.entry.answer if result.entry else None
                observations.append({
                    "case": case["id"], "theta": theta,
                    "insertion_order": [entry["id"] for entry in insertion],
                    "selected_entry": result.entry.metadata["id"] if result.entry else None,
                    "answer": answer, "similarity": result.similarity,
                    "match_type": result.match_type, "hit": result.hit,
                    "rejected_number_mismatch": result.rejected_number_mismatch,
                    "outcome": "miss" if not result.hit else "correct_hit"
                    if answer == query["reference_answer"] else "wrong_hit",
                    "reference": reference,
                    # Abstention is neither a correct nor an incorrect answer.
                    "reference_correct": None if reference["answer"] is None else
                    reference["answer"] == query["reference_answer"],
                })
    rows = []
    for case in fixture["cases"]:
        for theta in fixture["thresholds"]:
            group = [obs for obs in observations if obs["case"] == case["id"]
                     and obs["theta"] == theta]
            for policy in ("production_lookup", "example_abstain"):
                if policy == "production_lookup":
                    correct = sum(obs["outcome"] == "correct_hit" for obs in group)
                    wrong = sum(obs["outcome"] == "wrong_hit" for obs in group)
                    abstentions = 0
                else:
                    correct = sum(obs["reference_correct"] is True for obs in group)
                    wrong = sum(obs["reference_correct"] is False for obs in group)
                    abstentions = sum(obs["reference"]["decision"] == "abstain_conflict"
                                      for obs in group)
                answered = correct + wrong
                rows.append({"case": case["id"], "theta": theta, "policy": policy,
                             "queries": len(group), "answered": answered,
                             "correct_hits": correct, "wrong_hits": wrong,
                             "abstentions": abstentions,
                             "misses": len(group) - answered - abstentions,
                             "coverage": answered / len(group),
                             "precision": correct / answered if answered else None})
    return {"task_id": "AP347", "synthetic": True, "review_status": "not_reviewed",
            "fixture_sha256": sha256(canonical_json(fixture).encode()).hexdigest(),
            "hash_rule": "SHA-256 UTF-8 canonical JSON without newline",
            "numpy_version": np.__version__, "threshold_fitted": False,
            "tie_definition": "exact equality of float32 cosine scores",
            "provider_usage": None, "provider_cost": None,
            "observations": observations, "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    report = run_example()
    if args.output_dir is not None:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "fixture.json").write_text(canonical_json(fixture_cases()), encoding="utf-8")
        (args.output_dir / "results.json").write_text(canonical_json(report) + "\n", encoding="utf-8")
        pd.DataFrame(report["rows"]).to_csv(args.output_dir / "rows.csv", index=False)
        pd.json_normalize(report["observations"]).to_csv(
            args.output_dir / "observations.csv", index=False)
    print(pd.DataFrame(report["rows"]).to_string(index=False, na_rep="null"))


if __name__ == "__main__":
    main()
