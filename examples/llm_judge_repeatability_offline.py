"""Within-judge repeatability under a locked synthetic response schedule; no API."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import sys

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from examples.llm_judge_backend_disagreement_offline import EXAMPLES, digest
from src.routers.llm_router import LLMRouter, build_difficulty_prompt


SEED = 233
THRESHOLD = 0.5  # Fixed diagnostic setting, not a selected production threshold.
REPEATS = (0, 1, 2)
JUDGE = "flash"
QUERIES = tuple({"id": identity, "question": f"Synthetic repeatability question {identity}."}
                for identity in ("stable", "same-tier", "different-tier", "partial-parse",
                                 "all-parse", "unknown"))


def _response(difficulty, i, repeat):
    unknown = i == 5
    return {
        "text": "not JSON" if difficulty is None else json.dumps({"difficulty": difficulty}),
        "input_tokens": None if unknown else 100 + i,
        "output_tokens": None if unknown else 5 + repeat,
        "thinking_tokens": None,
        "cost_usd": None if unknown else (i + 1) * (repeat + 1) * .001,
        "latency_s": None if unknown else (i + 1) * .01,
        "extra": {"usage_missing": unknown},
    }


# Indexed by ID, then explicit repeat index; never inferred from invocation order.
SCHEDULE = {
    q["id"]: [_response(d, i, repeat) for repeat, d in enumerate(ratings)]
    for i, (q, ratings) in enumerate(zip(QUERIES, ((3, 3, 3), (1, 2, 1), (2, 3, 5),
                                                (5, None, 5), (None, None, None), (4, 4, 4)),
                                        strict=True))
}
MEASUREMENTS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd")


class ReplayClient:
    """Only exact prompts in the fixture are accepted; repeats are explicitly bound."""

    def __init__(self, schedule, examples):
        self.schedule = deepcopy(schedule)
        self.prompts = {build_difficulty_prompt(q["question"], examples=examples): q["id"]
                        for q in QUERIES}
        self.repeat = None
        self.ledger = []

    def generate(self, prompt):
        identity = self.prompts[prompt]
        if type(self.repeat) is not int or self.repeat not in REPEATS:
            raise AssertionError("repeat index must be bound before invocation")
        response = deepcopy(self.schedule[identity][self.repeat])
        self.ledger.append({"id": identity, "repeat": self.repeat,
                            "prompt_sha256": sha256(prompt.encode()).hexdigest(),
                            "response_sha256": digest(response)})
        return response


def agreement(rows):
    """All unordered repeat pairs of ONE question; invalid ratings are excluded."""
    pairs = list(combinations(rows, 2))
    valid = [(a, b) for a, b in pairs if a["difficulty"] is not None
             and b["difficulty"] is not None]
    da = sum(a["difficulty"] == b["difficulty"] for a, b in valid)
    ra = sum(a["tier"] == b["tier"] for a, b in pairs)
    return {"all_pairs_denominator": len(pairs), "valid_rating_pairs_denominator": len(valid),
            "excluded_invalid_rating_pairs": len(pairs) - len(valid),
            "difficulty_agreements_valid": da,
            "difficulty_agreement_rate_valid": da / len(valid) if valid else None,
            "routing_agreements_all": ra,
            "routing_agreement_rate_all": ra / len(pairs) if pairs else None,
            "both_fallback_pairs": sum(a["fallback"] and b["fallback"] for a, b in pairs)}


def summarize_overhead(rows):
    result = {"n_calls": len(rows), "fallback_count": sum(r["fallback"] for r in rows),
              "fallback_denominator": len(rows),
              "parse_error_count": sum(r["parse_error"] for r in rows)}
    for field in MEASUREMENTS:
        known = [r[field] for r in rows if r[field] is not None]
        subtotal = (math.fsum(known) if field == "cost_usd" else sum(known)) if known else None
        result[field] = {"known_count": len(known), "unknown_count": len(rows) - len(known),
                         "known_subtotal": subtotal,
                         "strict_total": subtotal if len(known) == len(rows) else None}
    return result


def _permutation(value, expected, name):
    order = list(expected) if value is None else list(value)
    if len(order) != len(expected) or set(order) != set(expected):
        raise ValueError(f"{name} must be a permutation of the locked scope")
    return order


def run_experiment(*, query_order=None, repeat_order=None):
    order = _permutation(query_order, [q["id"] for q in QUERIES], "query_order")
    repeats = _permutation(repeat_order, REPEATS, "repeat_order")
    examples = deepcopy(EXAMPLES)
    schedule = deepcopy(SCHEDULE)
    client = ReplayClient(schedule, examples)

    def factory(tier):
        if tier != JUDGE:
            raise AssertionError("judge must not change")
        return client

    router = LLMRouter(router_tier=JUDGE, examples=examples, client_factory=factory)
    questions = {q["id"]: q["question"] for q in QUERIES}
    records = []
    for repeat in repeats:
        client.repeat = repeat
        for identity in order:
            tiers, observations = router.route_with_telemetry([questions[identity]], THRESHOLD)
            call = client.ledger[-1]
            assert (call["id"], call["repeat"]) == (identity, repeat)
            observation = observations[0]
            records.append({"id": identity, "repeat": repeat, "tier": tiers[0],
                            "fallback": observation["difficulty"] is None,
                            "prompt_sha256": call["prompt_sha256"], **observation})
    assert len(records) == len(client.ledger) == len(router.telemetry) == len(QUERIES) * len(REPEATS)
    frame = pd.DataFrame(records, dtype=object).sort_values(["id", "repeat"])
    records = frame.to_dict("records")
    by_id = {}
    for identity, group in frame.groupby("id", sort=True):
        rows = group.to_dict("records")
        assert len({r["prompt_sha256"] for r in rows}) == 1
        by_id[identity] = {**agreement(rows), "overhead": summarize_overhead(rows)}
    count_keys = ("all_pairs_denominator", "valid_rating_pairs_denominator",
                  "excluded_invalid_rating_pairs", "difficulty_agreements_valid",
                  "routing_agreements_all", "both_fallback_pairs")
    pooled = {key: sum(row[key] for row in by_id.values()) for key in count_keys}
    for prefix, numerator, denominator in (
        ("difficulty_agreement_rate_valid", "difficulty_agreements_valid", "valid_rating_pairs_denominator"),
        ("routing_agreement_rate_all", "routing_agreements_all", "all_pairs_denominator"),
    ):
        pooled[prefix] = pooled[numerator] / pooled[denominator] if pooled[denominator] else None
    overhead = summarize_overhead(records)
    runtime_summary = router.telemetry_summary()
    assert runtime_summary["n_calls"] == overhead["n_calls"]
    assert runtime_summary["known_router_cost_usd"] == overhead["cost_usd"]["known_subtotal"]
    assert runtime_summary["total_router_cost_usd"] == overhead["cost_usd"]["strict_total"]
    assert examples == EXAMPLES and schedule == SCHEDULE
    return {
        "synthetic_only": True,
        "manifest": {"seed": SEED, "seed_semantics": "provenance only; fixed schedule, no RNG",
                     "judge": JUDGE, "threshold": THRESHOLD, "repeat_indices": list(REPEATS),
                     "questions": deepcopy(QUERIES), "questions_sha256": digest(QUERIES),
                     "few_shot": deepcopy(EXAMPLES), "few_shot_sha256": digest(EXAMPLES),
                     "schedule": schedule, "schedule_sha256": digest(schedule),
                     "prompt_sha256_by_id": {r["id"]: r["prompt_sha256"] for r in records},
                     "overhead_semantics": "synthetic metadata, not provider billing or measured latency",
                     "real_price_usd": None, "real_model_repeatability": None},
        "records": records, "by_id": by_id, "comparison": pooled, "overhead": overhead,
        "ledger": sorted(client.ledger, key=lambda r: (r["id"], r["repeat"])),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    # Normalize tuples in the manifest through strict JSON at the output boundary.
    text = json.dumps(run_experiment(), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
