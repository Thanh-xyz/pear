"""AP533: reason-only prompt controls, never a live judge experiment."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.routers.llm_router import FEW_SHOT_EXAMPLES, LLMRouter, build_difficulty_prompt

SEED = 533  # Identifier; no sampling.
CONDITIONS = ("original", "meaningless", "swapped")
QUERIES = ("Synthetic AP533 probe: count three dots.",
           "Synthetic AP533 malformed-response probe: count four dots.")
FIXTURES = ('{"difficulty": 3, "reason": "synthetic fixture, not reviewed"}',
            'not JSON')


def digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             allow_nan=False).encode()).hexdigest()


def make_conditions():
    baseline = deepcopy(list(FEW_SHOT_EXAMPLES))
    meaningless = deepcopy(baseline)
    swapped = deepcopy(baseline)
    for i in range(6):
        meaningless[i]["reason"] = "... ... ..."
        swapped[i]["reason"] = baseline[(i + 1) % 6]["reason"]
    return dict(zip(CONDITIONS, (baseline, meaningless, swapped), strict=True))


def validate_control(baseline, candidate):
    """Reject changes to count, order or ANY field other than reason."""
    if len(baseline) != 6 or len(candidate) != 6:
        raise ValueError("exactly six examples required")
    rows = []
    for position, (before, after) in enumerate(zip(baseline, candidate, strict=True), 1):
        if {k: v for k, v in before.items() if k != "reason"} != {
                k: v for k, v in after.items() if k != "reason"}:
            raise ValueError("non-reason field/order changed")
        if not isinstance(after.get("reason"), str) or not after["reason"].strip():
            raise ValueError("reason must be a nonempty string")
        for field in before:
            rows.append({"position": position, "id": before["id"], "field": field,
                         "before": before[field], "after": after[field],
                         "changed": before[field] != after[field]})
    return rows


class FixtureClient:
    """Strict allowlisted prompts; responses depend on query, NOT condition."""

    def __init__(self, examples):
        self.prompts = {build_difficulty_prompt(q, examples=examples): i
                        for i, q in enumerate(QUERIES)}
        self.calls = []

    def generate(self, prompt):
        if prompt not in self.prompts:
            raise ValueError("unexpected prompt")
        index = self.prompts[prompt]
        self.calls.append({"query_index": index, "prompt": prompt,
                           "prompt_sha256": sha256(prompt.encode()).hexdigest()})
        return {"text": FIXTURES[index], "extra": {"usage_missing": True},
                "input_tokens": None, "output_tokens": None, "thinking_tokens": None,
                "cost_usd": None, "latency_s": None}


def run_experiment():
    source_hash = digest(FEW_SHOT_EXAMPLES)
    conditions = make_conditions()
    baseline = conditions["original"]
    controls, prompts, responses = [], [], []
    for name, examples in conditions.items():
        controls.extend({"condition": name, **row}
                        for row in validate_control(baseline, examples))
        # Restore just reason and demand byte-identical production prompts.
        restored = deepcopy(examples)
        for original, record in zip(baseline, restored, strict=True):
            record["reason"] = original["reason"]
        for query in QUERIES:
            if build_difficulty_prompt(query, examples=restored) != build_difficulty_prompt(
                    query, examples=baseline):
                raise AssertionError("prompt changed outside rationale")
        client = FixtureClient(examples)
        router = LLMRouter(examples=examples, client_factory=lambda tier: client)
        tiers, observations = router.route_with_telemetry(QUERIES, threshold=0.5)
        if len(client.calls) != len(QUERIES):
            raise AssertionError("unexpected call count")
        prompts.extend({"condition": name, **call} for call in client.calls)
        responses.extend({"condition": name, "query_index": i, "tier": tier,
                          "synthetic": True, "review_status": "not_reviewed", **obs}
                         for i, (tier, obs) in enumerate(zip(tiers, observations, strict=True)))
    if digest(FEW_SHOT_EXAMPLES) != source_hash:
        raise AssertionError("source examples mutated")
    return {"task_id": "AP533", "synthetic": True, "review_status": "not_reviewed",
            "seed": SEED, "random_sampling": False, "source_examples_sha256": source_hash,
            "source_file_sha256": sha256(Path(__file__).resolve().parents[1].joinpath(
                "src/routers/llm_router.py").read_bytes()).hexdigest(),
            "fixture_sha256": digest([QUERIES, FIXTURES]),
            "examples_by_condition": conditions, "field_controls": controls,
            "prompts": prompts, "response_fixtures": responses,
            "scope": "Prompt invariants only; fixtures are not judge sensitivity evidence. "
                     "No validation evaluation; real overhead/usage/cost unknown."}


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
