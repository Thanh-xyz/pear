"""Synthetic prompt-order experiment through the real LLMRouter; never uses an API."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.routers.llm_router import LLMRouter


THRESHOLD = 0.5
EXAMPLES = tuple(
    {"id": f"synthetic-train-{i}", "split": "train",
     "question": f"Synthetic training problem {i}: count {i} objects.",
     "difficulty": difficulty, "reason": "Synthetic rating, not a reviewed math label."}
    for i, difficulty in enumerate((1, 2, 3, 3, 4, 5), 1)
)
ORDERS = {"original": (0, 1, 2, 3, 4, 5),
          "reversed": (5, 4, 3, 2, 1, 0),
          "rotated": (2, 3, 4, 5, 0, 1)}
QUERIES = (
    {"id": "q-a", "question": "Synthetic query: count red objects."},
    {"id": "q-b", "question": "Synthetic query: count blue objects."},
    {"id": "q-parse", "question": "Synthetic query: [malformed-response]"},
    {"id": "q-client", "question": "Synthetic query: [client-error]"},
)


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             allow_nan=False).encode("utf-8")).hexdigest()


class PromptClient:
    """Stateless prompt rule, not a table keyed by query ID or permutation name.

    Control: median-low of the sorted six ratings. Sensitive: first rating.
    Latency is an explicitly simulated constant, not a measured model latency.
    """

    def __init__(self, mode):
        if mode not in ("control", "sensitive"):
            raise ValueError("unknown mode")
        self.mode = mode
        self.ledger = []

    def generate(self, prompt):
        examples_part, query = prompt.rsplit("Đề bài cần đánh giá:\n", 1)
        ratings = [json.loads(line)["difficulty"]
                   for line in examples_part.splitlines() if line.startswith("{")]
        if len(ratings) != 6:
            raise ValueError("expected exactly six rendered examples")
        difficulty = sorted(ratings)[2] if self.mode == "control" else ratings[0]
        response = {"text": json.dumps({"difficulty": difficulty}),
                    "latency_s": 0.001, "cost_usd": None,
                    "input_tokens": None, "output_tokens": None,
                    "thinking_tokens": None, "extra": {"usage_missing": True}}
        if "[malformed-response]" in query:
            response["text"] = "not JSON"
        if "[client-error]" in query:
            response["error"] = "synthetic_client_error"
        self.ledger.append({"prompt_sha256": sha256(prompt.encode()).hexdigest(),
                            "query": query, "ratings": ratings,
                            "response": deepcopy(response)})
        return response


def run_experiment(*, reverse_queries=False, examples=EXAMPLES):
    """Run all predeclared orders, never choose a winning order or read held-out."""
    before = deepcopy(examples)
    queries = deepcopy(list(QUERIES))
    if reverse_queries:
        queries.reverse()
    rows, ledger, summaries = [], [], []
    for mode in ("control", "sensitive"):
        for order, indices in ORDERS.items():
            client = PromptClient(mode)
            ordered = [deepcopy(examples[i]) for i in indices]
            router = LLMRouter(examples=ordered, client_factory=lambda tier: client)
            tiers, telemetry = router.route_with_telemetry(
                [q["question"] for q in queries], threshold=THRESHOLD)
            assert len(client.ledger) == len(queries) == len(telemetry)
            for q, tier, observation, call in zip(
                    queries, tiers, telemetry, client.ledger, strict=True):
                key = {"mode": mode, "order": order, "id": q["id"]}
                assert call["query"] == q["question"]
                rows.append({**key, "tier": tier,
                             "fallback": bool(observation["parse_error"] or observation["error"]),
                             **observation})
                ledger.append({**key, **call})
            summaries.append({"mode": mode, "order": order,
                              "ledger_calls": len(client.ledger),
                              **router.telemetry_summary()})
    assert examples == before
    frame = pd.DataFrame(rows)
    baseline = frame[frame.order == "original"]
    paired = frame[frame.order != "original"].merge(
        baseline, on=["mode", "id"], suffixes=("", "_baseline"),
        validate="many_to_one")
    comparisons = []
    for row in paired.to_dict("records"):
        comparisons.append({
            "mode": row["mode"], "order": row["order"], "id": row["id"],
            "baseline_tier": row["tier_baseline"], "tier": row["tier"],
            "changed": row["tier"] != row["tier_baseline"],
            "baseline_fallback": row["fallback_baseline"], "fallback": row["fallback"],
            "baseline_overhead": {key: row[f"{key}_baseline"] for key in
                                  ("latency_s", "cost_usd", "input_tokens", "output_tokens", "thinking_tokens")},
            "overhead": {key: row[key] for key in
                         ("latency_s", "cost_usd", "input_tokens", "output_tokens", "thinking_tokens")},
        })
    key = lambda row: (row["mode"], row["order"], row["id"])
    return {"synthetic_only": True, "threshold": THRESHOLD,
            "latency_semantics": "simulated constant seconds per fake call, not wall-clock",
            "examples_sha256": digest(examples), "queries_sha256": digest(QUERIES),
            "example_ids_by_order": {name: [examples[i]["id"] for i in indices]
                                     for name, indices in ORDERS.items()},
            "observations": sorted(rows, key=key),
            "paired": sorted(comparisons, key=key),
            "ledger": sorted(ledger, key=key), "summaries": summaries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run_experiment()
    reverse = run_experiment(reverse_queries=True)
    assert result == reverse, "query order changed ID-aligned output"
    result["query_reversal_verified"] = True
    text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
