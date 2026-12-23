"""AP540 synthetic label-only negative control; no model or dataset I/O."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.routers.llm_router import FEW_SHOT_EXAMPLES, LLMRouter, build_difficulty_prompt

THRESHOLD = 0.5
PERMUTATIONS = {"baseline": (0, 1, 2, 3, 4, 5),
                "identity": (0, 1, 2, 3, 4, 5),
                "permuted": (5, 4, 0, 1, 2, 3)}
QUERIES = tuple({"id": f"AP540-probe-{name}",
                 "question": f"Synthetic AP540 probe: {name}.",
                 "source": "synthetic/AP540/v1", "review_status": "not_reviewed"}
                for name in ("within-tier", "cross-tier", "parse", "client", "stable"))


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             allow_nan=False).encode()).hexdigest()


def _response(value):
    if value == "parse":
        return {"text": "invalid JSON"}
    if value == "client":
        return {"text": '{"difficulty": 1}', "error": "synthetic_client_failure"}
    return {"text": json.dumps({"difficulty": value, "reason": "Synthetic response tape."})}


SCHEDULE = {arm: {q["id"]: _response(value)
                  for q, value in zip(QUERIES, values, strict=True)}
            for arm, values in (("baseline", (1, 3, "parse", "client", 5)),
                                ("identity", (1, 3, "parse", "client", 5)),
                                ("permuted", (2, 4, 5, "client", 5)))}


def validate_control(baseline, candidate):
    """Validate all record fields, including fields not rendered by the router."""
    if len(baseline) != 6 or len(candidate) != 6:
        raise ValueError("exactly six examples required")
    for before, after in zip(baseline, candidate, strict=True):
        if any(type(row.get("difficulty")) is not int or
               not 1 <= row["difficulty"] <= 5 for row in (before, after)):
            raise ValueError("invalid difficulty")
        if {k: v for k, v in before.items() if k != "difficulty"} != {
                k: v for k, v in after.items() if k != "difficulty"}:
            raise ValueError("non-difficulty field/order changed")
    if Counter(r["difficulty"] for r in baseline) != Counter(r["difficulty"] for r in candidate):
        raise ValueError("difficulty histogram changed")
    return [{"position": i, "id": a["id"], "before": a["difficulty"],
             "after": b["difficulty"], "changed": a["difficulty"] != b["difficulty"]}
            for i, (a, b) in enumerate(zip(baseline, candidate, strict=True), 1)]


def make_conditions():
    baseline = deepcopy(list(FEW_SHOT_EXAMPLES))
    result = {}
    for arm, permutation in PERMUTATIONS.items():
        if sorted(permutation) != list(range(6)):
            raise ValueError("invalid permutation")
        examples = deepcopy(baseline)
        for row, index in zip(examples, permutation, strict=True):
            row["difficulty"] = baseline[index]["difficulty"]
        validate_control(baseline, examples)
        result[arm] = examples
    if sum(r["changed"] for r in validate_control(baseline, result["permuted"])) < 2:
        raise ValueError("negative control must relabel at least two examples")
    return result


class ScheduledClient:
    """Allowlisted exact production prompts, fixed responses keyed by query ID."""

    def __init__(self, arm, examples):
        if arm not in PERMUTATIONS or examples != make_conditions()[arm]:
            raise ValueError("unregistered condition")
        self.arm = arm
        self.by_prompt = {build_difficulty_prompt(q["question"], examples=examples): q["id"]
                          for q in QUERIES}
        self.ledger = []

    def generate(self, prompt):
        if prompt not in self.by_prompt:
            raise ValueError("unexpected prompt")
        query_id = self.by_prompt[prompt]
        response = {**deepcopy(SCHEDULE[self.arm][query_id]),
                    "input_tokens": None, "output_tokens": None, "thinking_tokens": None,
                    "cost_usd": None, "latency_s": None, "extra": {"usage_missing": True}}
        self.ledger.append({"condition": self.arm, "id": query_id, "prompt": prompt,
                            "prompt_sha256": sha256(prompt.encode()).hexdigest(),
                            "response": deepcopy(response)})
        return response


def run_experiment(*, panel=QUERIES):
    before = digest([FEW_SHOT_EXAMPLES, QUERIES, PERMUTATIONS, SCHEDULE])
    panel = deepcopy(list(panel))
    if (len(panel) != len(QUERIES) or
            {q["id"]: q for q in panel} != {q["id"]: q for q in QUERIES}):
        raise ValueError("panel must contain each locked synthetic query exactly once")
    conditions = make_conditions()
    controls, ledger, observations = [], [], []
    for arm, examples in conditions.items():
        controls.extend({"condition": arm, **r}
                        for r in validate_control(conditions["baseline"], examples))
        restored = deepcopy(examples)
        for row, base in zip(restored, conditions["baseline"], strict=True):
            row["difficulty"] = base["difficulty"]
        for q in panel:
            if build_difficulty_prompt(q["question"], examples=restored) != build_difficulty_prompt(
                    q["question"], examples=conditions["baseline"]):
                raise AssertionError("prompt differs outside difficulty")
        client = ScheduledClient(arm, examples)
        router = LLMRouter(examples=examples, client_factory=lambda tier: client)
        tiers, telemetry = router.route_with_telemetry(
            [q["question"] for q in panel], threshold=THRESHOLD)
        if len(client.ledger) != len(panel):
            raise AssertionError("unexpected request count")
        for q, tier, obs, call in zip(panel, tiers, telemetry, client.ledger, strict=True):
            if q["id"] != call["id"]:
                raise AssertionError("query/call mismatch")
            observations.append({"condition": arm, "id": q["id"], "tier": tier,
                                 "fallback": bool(obs["parse_error"] or obs["error"]), **obs})
        ledger.extend(client.ledger)
    baseline = {r["id"]: r for r in observations if r["condition"] == "baseline"}
    paired = []
    for row in observations:
        if row["condition"] == "baseline":
            continue
        base = baseline[row["id"]]
        valid = base["difficulty"] is not None and row["difficulty"] is not None
        pair = {"condition": row["condition"], "id": row["id"],
                "difficulty_comparable": valid}
        for field in ("difficulty", "tier", "fallback"):
            pair[f"baseline_{field}"] = base[field]
            pair[field] = row[field]
            pair[f"{field}_changed"] = (row[field] != base[field]
                                         if field != "difficulty" or valid else None)
        paired.append(pair)
    if digest([FEW_SHOT_EXAMPLES, QUERIES, PERMUTATIONS, SCHEDULE]) != before:
        raise AssertionError("source fixture mutated")
    return {"task_id": "AP540", "synthetic_only": True, "review_status": "not_reviewed",
            "threshold": THRESHOLD, "random_sampling": False,
            "source_examples_sha256": digest(FEW_SHOT_EXAMPLES),
            "source_file_sha256": sha256(Path(__file__).resolve().parents[1].joinpath(
                "src/routers/llm_router.py").read_bytes()).hexdigest(),
            "fixture_sha256": before, "schedule_sha256": digest(SCHEDULE),
            "permutations": PERMUTATIONS, "examples_by_condition": conditions,
            "panel": panel, "field_controls": controls, "ledger": ledger,
            "observations": observations, "paired": paired,
            "scope": "Synthetic response tape tests the harness only; it cannot establish whether "
                     "an LLM uses few-shot labels. No real val/test evaluation. "
                     "Train provenance is unchanged; permuted labels are not gold. "
                     "Live latency, usage and cost unknown."}


def paired_table(result):
    return pd.DataFrame(result["paired"], dtype=object)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run_experiment()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2,
                                     allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
