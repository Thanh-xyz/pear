"""Fixed-query, fixed-theta synthetic corpus sensitivity demonstration.

Run from the repository root with ``.venv/bin/python -m
examples.cache_distractor_offline``. No encoder, model, network or input file.
"""
from __future__ import annotations

from dataclasses import dataclass
import json

import pandas as pd

from eval.cache_eval import evaluate_cache_thresholds
from src.cache import SemanticCache


THETA = 0.95  # Demonstration constant, NOT a deployment recommendation.


@dataclass(frozen=True)
class Entry:
    key: str
    question: str
    answer: str
    vector: tuple[float, ...]
    tier: str = "local"


@dataclass(frozen=True)
class Query:
    key: str
    question: str
    vector: tuple[float, ...]
    target: str
    is_paraphrase: bool


ENTRIES = (
    Entry("sum", "Tính tổng 1 và 2", "3", (0.96, 0, 0.28, 0)),
    Entry("other_sum", "Tính tổng 3 và 4", "7", (0, 1, 0, 0)),
    Entry("distractor", "Tính tích 1 và 2", "2", (1, 0, 0, 0)),
)
QUERIES = (
    Query("paraphrase", "Cộng 1 với 2", (1, 0, 0, 0), "sum", True),
    Query("stable_paraphrase", "Cộng 3 với 4", (0, 1, 0, 0), "other_sum", True),
    Query("changed_number", "Cộng 9 với 2", (1, 0, 0, 0), "sum", False),
    Query("unrelated_miss", "Giải thích hình tròn", (0, 0, 0, 1), "distractor", False),
)
# Strictly nested corpora. Queries, vectors, theta and guard never change.
CORPORA = (("empty", ()), ("baseline", ENTRIES[:2]), ("with_distractor", ENTRIES))


def compatible_pairs() -> list[dict]:
    """Full-corpus fixture for the existing shared-cache pair-target evaluator.

    The unrelated negative pair supplies the distractor base without adding a
    query. Its label means no acceptable hit, not corpus-wide relevance.
    """
    entries = {entry.key: entry for entry in ENTRIES}
    return [
        {
            "base_question": entries[q.target].question,
            "query_question": q.question,
            "is_paraphrase": q.is_paraphrase,
            "base_embedding": entries[q.target].vector,
            "query_embedding": q.vector,
            "base_answer": entries[q.target].answer,
            "tier": entries[q.target].tier,
        }
        for q in QUERIES
    ]


def run_example() -> dict:
    """Observe public put/get results; summarize only this controlled example."""
    rows, observations = [], []
    for name, corpus in CORPORA:
        cache = SemanticCache(threshold=THETA, require_same_numbers=True)
        for entry in corpus:
            cache.put(entry.question, entry.answer, entry.tier,
                      embedding=entry.vector, metadata={"key": entry.key})
        correct = wrong = false = misses = 0
        for query in QUERIES:
            result = cache.get(query.question, embedding=query.vector)
            returned = result.entry.metadata["key"] if result.entry else None
            if not result.hit:
                outcome = "miss"
                misses += 1
            elif not query.is_paraphrase:
                outcome = "false_hit"
                false += 1
            elif returned == query.target:
                outcome = "correct_entry"
                correct += 1
            else:
                outcome = "wrong_entry"
                wrong += 1
            observations.append({
                "corpus": name, "query": query.key, "target": query.target,
                "returned": returned, "outcome": outcome,
                "match_type": result.match_type, "similarity": result.similarity,
                "rejected_number_mismatch": result.rejected_number_mismatch,
                "answer": result.entry.answer if result.entry else None,
                "tier": result.entry.tier if result.entry else None,
            })
        hits = correct + wrong + false
        rows.append({
            "corpus": name, "theta": THETA, "require_same_numbers": True,
            "cache_size": len(cache), "total_queries": len(QUERIES),
            "correct_entry_hits": correct, "wrong_entry_hits": wrong,
            "false_hits": false, "misses": misses, "evaluated_hits": hits,
            "correct_hit_precision_denominator": hits,
            "correct_hit_precision": correct / hits if hits else None,
        })

    reference = evaluate_cache_thresholds(
        compatible_pairs(), thresholds=(THETA,), require_same_numbers_options=(True,),
    )[0]
    fields = ("theta", "require_same_numbers", "cache_size", "total_queries",
              "correct_entry_hits", "wrong_entry_hits", "false_hits", "misses",
              "evaluated_hits", "correct_hit_precision_denominator", "correct_hit_precision")
    # No evaluator clone: cross-check the actual current evaluator's output.
    for field in fields:
        if rows[-1][field] != reference[field]:
            raise AssertionError(f"Evaluator mismatch: {field}")
    return {
        "synthetic": True, "theta": THETA,
        "evaluation_protocol": reference["evaluation_protocol"],
        "precision_definition": "correct_entry_hits / evaluated_hits; null for zero hits",
        "rows": rows, "observations": observations,
        "evaluator_crosscheck": {field: reference[field] for field in fields},
    }


def main() -> None:
    report = run_example()
    print(pd.DataFrame(report["rows"]).to_string(index=False, na_rep="null"))
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
