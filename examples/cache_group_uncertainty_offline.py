"""Synthetic frozen-theta replay through the real evaluator and SemanticCache."""
from __future__ import annotations

import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.cache_eval import evaluate_cache_thresholds
from eval.cache_group_uncertainty import bootstrap_cache_groups
from examples.cache_val_lock_offline import build_fixture
from src.cache import SemanticCache, normalize_math_text

THETA = 0.95  # illustrative fixed configuration, NOT a newly selected theta


def run_example(*, n_bootstrap=2000, seed=42):
    _, fixture = build_fixture()
    # Explicit group_id already authored in fixture, never inferred from IDs/order.
    evaluator = evaluate_cache_thresholds(
        [r["pair"] for r in fixture], thresholds=(THETA,),
        require_same_numbers_options=(False,))[0]
    cache = SemanticCache(threshold=THETA, require_same_numbers=False)
    seen = set()
    for row in fixture:
        pair = row["pair"]
        key = normalize_math_text(pair["base_question"])
        if key not in seen:
            cache.put(pair["base_question"], pair["base_answer"], pair["tier"],
                      embedding=pair["base_embedding"])
            seen.add(key)
    outcomes = []
    for row in fixture:
        pair = row["pair"]
        result = cache.get(pair["query_question"], embedding=pair["query_embedding"])
        correct = (pair["is_paraphrase"] and result.entry is not None
                   and result.entry.normalized == normalize_math_text(pair["base_question"]))
        outcomes.append({"id": row["id"], "group_id": row["group_id"], "theta": THETA,
                         "hit": bool(result.hit), "is_paraphrase": pair["is_paraphrase"],
                         "entry_correct": bool(correct) if result.hit else None})
    uncertainty = bootstrap_cache_groups(outcomes, theta=THETA, n_bootstrap=n_bootstrap, seed=seed)
    for key in ("evaluated_hits", "correct_entry_hits", "false_hits", "wrong_entry_hits"):
        assert uncertainty["counts"][key] == evaluator[key]
    # Timings deliberately omitted: this task does not measure latency.
    return {"source": "synthetic", "scope": "offline_preparation_only_not_100_real_pairs",
            "require_same_numbers": False, "outcomes": outcomes,
            "evaluator": {k: evaluator[k] for k in (
                "tp", "fp", "wrong_entry_hits", "evaluated_hits", "correct_hit_precision", "false_hit_rate")},
            "uncertainty": uncertainty}


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
