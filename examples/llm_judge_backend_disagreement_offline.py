"""Paired synthetic local/Flash router decisions; no provider configuration or API."""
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


THRESHOLD = 0.5
EXAMPLES = (
    {"id": "synthetic-train-easy", "question": "Count two objects.",
     "difficulty": 1, "reason": "Synthetic easy example."},
    {"id": "synthetic-train-hard", "question": "Optimize a constrained expression.",
     "difficulty": 5, "reason": "Synthetic hard example."},
)
QUERIES = tuple({"id": identity, "question": f"Synthetic question {identity}: count objects."}
                for identity in ("agree", "same-tier", "different-tier", "one-parse",
                                 "both-parse", "unknown"))


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             allow_nan=False).encode()).hexdigest()


def _response(difficulty, index, backend):
    unknown = index == 5
    return {
        "text": "not JSON" if difficulty is None else json.dumps({"difficulty": difficulty}),
        "cost_usd": None if unknown else (index + 1) * (0.001 if backend == "local" else 0.003),
        "latency_s": None if unknown else (index + 1) * (0.01 if backend == "local" else 0.02),
        "input_tokens": None if unknown else 100 + index,
        "output_tokens": None if unknown else 5 + index,
        "thinking_tokens": None,
        "extra": {"usage_missing": unknown},
    }


# Locked before any execution; no outputs are inferred from measured latency/cost.
RESPONSES = {
    backend: {q["id"]: _response(d, i, backend)
              for i, (q, d) in enumerate(zip(QUERIES, difficulties, strict=True))}
    for backend, difficulties in (("local", (3, 1, 2, None, None, 5)),
                                  ("flash", (3, 2, 3, 5, None, 5)))
}


class ScheduledClient:
    """Exact prompt lookup, independent of invocation order and display name."""

    def __init__(self, backend, examples):
        self.schedule = {
            build_difficulty_prompt(q["question"], examples=examples):
            (q["id"], deepcopy(RESPONSES[backend][q["id"]])) for q in QUERIES
        }
        self.ledger = []

    def generate(self, prompt):
        identity, response = self.schedule[prompt]
        self.ledger.append({"id": identity, "prompt_sha256": sha256(prompt.encode()).hexdigest(),
                            "response_sha256": digest(response)})
        return deepcopy(response)


def summarize_pairs(paired):
    """Decision comparisons only. Missing ratings never become valid agreements."""
    valid = [r for r in paired if r["left"]["difficulty"] is not None
             and r["right"]["difficulty"] is not None]
    n, nv = len(paired), len(valid)
    tier_matrix = [[0] * 3 for _ in range(3)]
    valid_tier_matrix = [[0] * 3 for _ in range(3)]
    difficulty_matrix = [[0] * 5 for _ in range(5)]
    for r in paired:
        tier_matrix[r["left"]["tier"]][r["right"]["tier"]] += 1
    for r in valid:
        a, b = r["left"], r["right"]
        valid_tier_matrix[a["tier"]][b["tier"]] += 1
        difficulty_matrix[a["difficulty"] - 1][b["difficulty"] - 1] += 1
    tier_disagree = sum(r["left"]["tier"] != r["right"]["tier"] for r in paired)
    valid_disagree = sum(r["left"]["tier"] != r["right"]["tier"] for r in valid)
    difficulty_agree = sum(r["left"]["difficulty"] == r["right"]["difficulty"] for r in valid)
    return {
        "all_pairs_denominator": n, "valid_pairs_denominator": nv,
        "excluded_invalid_pairs": n - nv,
        "tier_disagreements_all": tier_disagree,
        "tier_disagreement_rate_all": tier_disagree / n if n else None,
        "tier_disagreements_valid": valid_disagree,
        "tier_disagreement_rate_valid": valid_disagree / nv if nv else None,
        "difficulty_agreements_valid": difficulty_agree,
        "difficulty_agreement_rate_valid": difficulty_agree / nv if nv else None,
        "both_fallback_pairs": sum(r["left"]["fallback"] and r["right"]["fallback"] for r in paired),
        "tier_matrix_all": {"denominator": n, "labels": [0, 1, 2], "counts": tier_matrix},
        "tier_matrix_valid": {"denominator": nv, "labels": [0, 1, 2], "counts": valid_tier_matrix},
        "difficulty_matrix_valid": {"denominator": nv, "labels": [1, 2, 3, 4, 5],
                                    "counts": difficulty_matrix},
    }


def run_experiment(*, query_order=None, backend_names=("local", "flash")):
    """One real LLMRouter call per ID/backend; only the client responses are fake."""
    ids = [q["id"] for q in QUERIES]
    order = ids if query_order is None else list(query_order)
    if len(order) != len(ids) or set(order) != set(ids):
        raise ValueError("query_order must be a permutation of all fixture IDs")
    if (len(backend_names) != 2 or any(not isinstance(n, str) or not n for n in backend_names)
            or backend_names[0] == backend_names[1]):
        raise ValueError("two distinct nonempty backend names required")
    questions = {q["id"]: q["question"] for q in QUERIES}
    records, ledgers, overhead = [], {}, {}
    examples = deepcopy(EXAMPLES)
    for slot, (backend, name) in enumerate(zip(("local", "flash"), backend_names, strict=True)):
        client = ScheduledClient(backend, examples)

        def factory(tier):
            if tier != backend:
                raise AssertionError("wrong backend tier")
            return client

        router = LLMRouter(router_tier=backend, examples=deepcopy(examples), client_factory=factory)
        tiers, observations = router.route_with_telemetry([questions[i] for i in order], THRESHOLD)
        assert len(client.ledger) == len(order) == len(observations)
        for identity, tier, observation, call in zip(order, tiers, observations, client.ledger, strict=True):
            assert call["id"] == identity
            records.append({"id": identity, "slot": slot, "tier": tier,
                            "fallback": observation["difficulty"] is None,
                            "valid_parse": observation["difficulty"] is not None,
                            "prompt_sha256": call["prompt_sha256"], **observation})
        ledgers[name] = sorted(deepcopy(client.ledger), key=lambda r: r["id"])
        overhead[name] = router.telemetry_summary()
        # JSON object keys are strings; normalize runtime integer rating bins.
        overhead[name]["difficulty_counts"] = {
            str(k): v for k, v in overhead[name]["difficulty_counts"].items()
        }
    frame = pd.DataFrame(records, dtype=object)
    joined = frame[frame.slot == 0].merge(frame[frame.slot == 1], on="id",
                                        suffixes=("_left", "_right"), validate="one_to_one")
    paired = []
    fields = [k for k in frame.columns if k not in ("id", "slot")]
    for row in joined.to_dict("records"):
        assert row["prompt_sha256_left"] == row["prompt_sha256_right"]
        paired.append({"id": row["id"], **{side: {k: row[f"{k}_{side}"] for k in fields}
                                          for side in ("left", "right")}})
    paired.sort(key=lambda r: r["id"])
    assert examples == EXAMPLES
    return {
        "synthetic_only": True,
        "manifest": {"questions_sha256": digest(QUERIES), "few_shot_sha256": digest(EXAMPLES),
                     "response_schedule_sha256": digest(RESPONSES), "threshold": THRESHOLD,
                     "backend_names": list(backend_names),
                     "matrix_axes": "rows=left, columns=right",
                     "overhead_semantics": "synthetic response metadata, not measured wall-clock or provider billing",
                     "real_prices": None, "real_latency": None},
        "paired": paired, "comparison": summarize_pairs(paired),
        "overhead_by_backend": overhead, "ledger_by_backend": ledgers,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    text = json.dumps(run_experiment(), ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
