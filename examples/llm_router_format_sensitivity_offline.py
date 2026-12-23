"""Paired synthetic response-format intervention through the production router.

Run: .venv/bin/python -m examples.llm_router_format_sensitivity_offline
No client configuration, credentials, dataset or solver calls are needed.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from src.routers.llm_router import LLMRouter


THRESHOLD = 0.5  # Fixed verification setting, not tuned or selected by this run.
CONDITIONS = ("standard", "broken_json", "duplicate_key", "wrong_type", "client_error")
MEASUREMENTS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")


@dataclass(frozen=True)
class Case:
    id: str
    question: str
    difficulty: int


FIXTURE = tuple(Case(f"format-{i:03}", f"Synthetic format probe {i}", d)
                for i, d in enumerate((1, 2, 3, 4, 5, 1), 1))

# Independent solver-outcome observations: not a function of difficulty, routing
# labels, response validity, or the fake factory. None means unobserved, not wrong.
CORRECTNESS = {
    "format-001": (False, False, True),
    "format-002": (True, False, False),
    "format-003": (False, True, False),
    "format-004": (False, False, True),
    "format-005": (True, True, False),
    "format-006": (True, False, None),
}


def canonical_hash(value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class FakeFactory:
    """Finite response tape; has no access to independent correctness data."""

    def __init__(self, fixture, condition):
        if condition not in CONDITIONS:
            raise ValueError("Unknown condition")
        self.fixture = tuple(fixture)
        self.condition = condition
        self.calls = 0
        self.prompts = []
        self.responses = []

    def __call__(self, tier):
        if tier != "flash":
            raise AssertionError("Unexpected router tier")

        def generate(prompt):
            index = self.calls
            self.calls += 1
            if index >= len(self.fixture):
                raise AssertionError("Tape exhausted")
            row = self.fixture[index]
            self.prompts.append(prompt)
            if not prompt.endswith(row.question):
                raise AssertionError("Question alignment changed")
            text = json.dumps({"difficulty": row.difficulty, "reason": "synthetic"})
            if self.condition == "broken_json":
                text = text[:-1]
            elif self.condition == "duplicate_key":
                text = '{"difficulty":%d,"difficulty":%d}' % (row.difficulty, row.difficulty)
            elif self.condition == "wrong_type":
                text = json.dumps({"difficulty": str(row.difficulty), "reason": "synthetic"})
            response = {"text": text}
            if self.condition == "client_error":
                response["error"] = "synthetic_error_with_valid_text"
            # Deliberate partial coverage; numbers are fixture metadata, not
            # measured billing, tokenization, wall-clock or network latency.
            if index == 0:
                response.update(input_tokens=10, output_tokens=2, thinking_tokens=0,
                                cost_usd=0.001, latency_s=0.02)
            self.responses.append(deepcopy(response))
            return response

        return SimpleNamespace(generate=generate)


def run_example(fixture=FIXTURE, correctness=None):
    fixture = tuple(fixture)
    correctness = deepcopy(CORRECTNESS if correctness is None else correctness)
    original = deepcopy((fixture, correctness))
    ids = [case.id for case in fixture]
    if not ids or any(not isinstance(id_, str) or not id_.strip() for id_ in ids) or len(set(ids)) != len(ids):
        raise ValueError("Unique nonempty string IDs required")
    for id_, outcomes in correctness.items():
        if len(outcomes) != 3 or any(v is not None and type(v) is not bool for v in outcomes):
            raise ValueError(f"Three nullable boolean observations required: {id_}")
    rows, overhead, summaries = [], [], []
    calls = 0
    standard_prompts = None
    for condition in CONDITIONS:
        factory = FakeFactory(fixture, condition)
        router = LLMRouter(client_factory=factory)  # Real default prompt/examples.
        questions = [case.question for case in fixture]
        before_questions = deepcopy(questions)
        tiers, observations = router.route_with_telemetry(questions, threshold=THRESHOLD)
        assert questions == before_questions
        assert factory.calls == len(fixture)
        assert len(tiers) == len(observations) == len(fixture)
        if standard_prompts is None:
            standard_prompts = factory.prompts
        assert factory.prompts == standard_prompts  # Only response changes.
        calls += factory.calls
        for case, tier, observation in zip(fixture, tiers, observations, strict=True):
            outcomes = correctness.get(case.id, (None, None, None))
            rows.append({"id": case.id, "condition": condition, "tier": tier,
                         "correctness": outcomes[tier],
                         "fallback": observation["difficulty"] is None,
                         "client_error": observation["error"] is not None,
                         **deepcopy(observation)})
        for field in MEASUREMENTS:
            known = [o[field] for o in observations if o[field] is not None]
            overhead.append({"condition": condition, "measurement": field,
                             "known_count": len(known), "unknown_count": len(fixture) - len(known),
                             "known_subtotal": sum(known) if known else None,
                             "strict_total": sum(known) if len(known) == len(fixture) else None})
        summaries.append({"condition": condition, **router.telemetry_summary()})
    assert calls == len(fixture) * len(CONDITIONS)
    assert (fixture, correctness) == original
    table = pd.DataFrame(rows, dtype=object)
    baseline = {r["id"]: r for r in rows if r["condition"] == "standard"}
    matrices, comparisons = [], []
    for condition in CONDITIONS[1:]:
        variants = [r for r in rows if r["condition"] == condition]
        for base_tier in range(3):
            for variant_tier in range(3):
                matrices.append({"condition": condition, "standard_tier": base_tier,
                                 "variant_tier": variant_tier,
                                 "count": sum(baseline[r["id"]]["tier"] == base_tier and
                                              r["tier"] == variant_tier for r in variants)})
        paired = [(baseline[r["id"]]["correctness"], r["correctness"]) for r in variants
                  if baseline[r["id"]]["correctness"] is not None and r["correctness"] is not None]
        comparisons.append({"condition": condition, "n_ids": len(variants),
                            "parse_error": sum(r["parse_error"] for r in variants),
                            "client_error": sum(r["client_error"] for r in variants),
                            "fallback": sum(r["fallback"] for r in variants),
                            "observed_correctness_pairs": len(paired),
                            "unobserved_correctness_pairs": len(variants) - len(paired),
                            "improved": sum(not a and b for a, b in paired),
                            "degraded": sum(a and not b for a, b in paired),
                            "unchanged": sum(a == b for a, b in paired)})
    return {"observations": table, "transitions": pd.DataFrame(matrices),
            "comparisons": pd.DataFrame(comparisons),
            "overhead": pd.DataFrame(overhead, dtype=object),
            "metadata": {"threshold": THRESHOLD, "generation_calls": calls,
                         "fixture_sha256": canonical_hash([asdict(c) for c in fixture]),
                         "correctness_sha256": canonical_hash(correctness),
                         "router_summaries": summaries, "live_calls": 0,
                         "scope": "synthetic mechanism only; no solver inference",
                         "real_model_robustness": None, "real_overhead": None}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    result = run_example()
    for name, value in result.items():
        print(name)
        print(value.to_string(index=False) if isinstance(value, pd.DataFrame)
              else json.dumps(value, ensure_ascii=False, indent=2))
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for name, value in result.items():
            if isinstance(value, pd.DataFrame):
                # JSON retains missing telemetry as null (CSV has no null type).
                (args.output_dir / f"{name}.json").write_text(
                    json.dumps(value.to_dict("records"), ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")
            else:
                (args.output_dir / f"{name}.json").write_text(
                    json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
