"""Locked synthetic 0/2/4/6-shot ablation through LLMRouter, without live I/O."""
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

from src.routers.llm_router import LLMRouter, build_difficulty_prompt


COUNTS = (0, 2, 4, 6)
THRESHOLD = 0.5
EXAMPLES = tuple(
    {"id": f"count-train-{i}", "split": "train", "source": "synthetic",
     "question": f"Synthetic count training item {i}: count {i} circles.",
     "difficulty": rating, "reason": "Synthetic fixture, not a quality label."}
    for i, rating in enumerate((1, 2, 3, 3, 4, 5), 1)
)
QUERIES = tuple(
    {"id": f"count-eval-{color}", "split": "eval", "source": "synthetic",
     "question": f"Synthetic count evaluation: count {color} squares."}
    for color in ("red", "blue", "green")
)
# Preregistered fake JSON ratings, keyed by count and evaluation ID. These are
# not predictions, gold, or an estimate of the effect of adding demonstrations.
SCHEDULE = {
    count: {q["id"]: json.dumps({"difficulty": rating, "reason": "Locked fake response."})
            for q, rating in zip(QUERIES, ratings, strict=True)}
    for count, ratings in zip(COUNTS, ((1, 3, 5), (2, 3, 4), (1, 3, 4), (2, 3, 5)), strict=True)
}


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             allow_nan=False).encode("utf-8")).hexdigest()


def manifest_entry(record):
    return {"id": record["id"], "split": record["split"], "source": record["source"],
            "record_sha256": digest(record),
            "question_sha256": sha256(record["question"].encode("utf-8")).hexdigest()}


class ScheduledClient:
    """Record and validate the exact rendered prompt before serving locked JSON."""

    def __init__(self, count):
        if count not in COUNTS:
            raise ValueError("unregistered example count")
        self.count = count
        self.ledger = []
        self.by_question = {q["question"]: q for q in QUERIES}

    def generate(self, prompt):
        query = prompt.rsplit("Đề bài cần đánh giá:\n", 1)[1]
        question_id = self.by_question[query]["id"]
        if prompt != build_difficulty_prompt(query, examples=EXAMPLES[:self.count]):
            raise ValueError("prompt differs from locked prefix")
        # Deliberately missing telemetry on one ID exercises null preservation.
        latency = None if question_id == "count-eval-green" else (self.count + 1) / 1000
        response = {"text": SCHEDULE[self.count][question_id], "latency_s": latency,
                    "cost_usd": None, "input_tokens": None, "output_tokens": None,
                    "thinking_tokens": None, "extra": {"usage_missing": True}}
        self.ledger.append({"count": self.count, "id": question_id, "prompt": prompt,
                            "prompt_sha256": sha256(prompt.encode("utf-8")).hexdigest(),
                            "prompt_chars": len(prompt), "prompt_bytes": len(prompt.encode("utf-8")),
                            "response": deepcopy(response)})
        return response


def run_experiment():
    """One fixed-order evaluation pass per count; no selection or dataset access."""
    before = digest([EXAMPLES, QUERIES, SCHEDULE])
    train, evaluation = deepcopy(EXAMPLES), deepcopy(QUERIES)
    assert all(e["split"] == "train" and e["source"] == "synthetic" for e in train)
    assert all(q["split"] == "eval" and q["source"] == "synthetic" for q in evaluation)
    assert len({r["id"] for r in (*train, *evaluation)}) == len(train) + len(evaluation)
    assert len({r["question"] for r in (*train, *evaluation)}) == len(train) + len(evaluation)
    rows, ledger, summaries = [], [], []
    for count in COUNTS:
        client = ScheduledClient(count)
        router = LLMRouter(examples=train[:count], client_factory=lambda tier: client)
        tiers, telemetry = router.route_with_telemetry(
            [q["question"] for q in evaluation], threshold=THRESHOLD)
        assert len(client.ledger) == len(evaluation) == len(telemetry)
        for question, tier, observation, call in zip(evaluation, tiers, telemetry, client.ledger, strict=True):
            assert call["id"] == question["id"]
            rows.append({"count": count, "id": question["id"], "tier": tier,
                         "prompt_chars": call["prompt_chars"], "prompt_bytes": call["prompt_bytes"],
                         **observation})
        ledger.extend(client.ledger)
        summary = router.telemetry_summary()
        # Router histograms use integer keys internally; JSON object keys are strings.
        summary["difficulty_counts"] = {str(k): v for k, v in summary["difficulty_counts"].items()}
        summaries.append({"count": count, "expected_requests": len(evaluation),
                          "recorded_requests": len(client.ledger), **summary})
    assert digest([EXAMPLES, QUERIES, SCHEDULE]) == before
    return {"synthetic_only": True, "threshold": THRESHOLD,
            "latency_semantics": "simulated router seconds, not wall-clock or live latency; missing stays null",
            "cost_semantics": "unknown; no live pricing or usage measurement",
            "manifest": {"train": [manifest_entry(e) for e in train],
                         "eval": [manifest_entry(q) for q in evaluation],
                         "examples_sha256": digest(EXAMPLES), "queries_sha256": digest(QUERIES),
                         "schedule_sha256": digest(SCHEDULE),
                         "configs": [{"count": count, "example_ids": [e["id"] for e in train[:count]],
                                      "eval_ids": [q["id"] for q in evaluation]} for count in COUNTS]},
            "observations": rows, "ledger": ledger, "summaries": summaries}


def observation_table(result):
    """Tabular export preserves missing telemetry as Python None, not NaN."""
    return pd.DataFrame(result["observations"], dtype=object)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run_experiment()
    text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
