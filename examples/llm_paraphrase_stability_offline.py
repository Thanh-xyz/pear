"""Finite synthetic paraphrase intervention, not an evaluation of a live judge.

Run with .venv/bin/python -m examples.llm_paraphrase_stability_offline.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from src.routers.llm_router import FEW_SHOT_EXAMPLES, LLMRouter, build_difficulty_prompt


THRESHOLD = 0.5  # Fixed mechanism check, not a deployment recommendation.
VARIANTS = ("base", "paraphrase")
MEASUREMENTS = ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s")


@dataclass(frozen=True)
class Case:
    group_id: str
    variant_id: str
    question: str
    response: str


def rating(value):
    return json.dumps({"difficulty": value, "reason": "synthetic prescribed response"})


# Membership is authored before routing, never inferred from ratings/tiers.
# Equivalent mathematical tasks; ratings below are interventions, not gold labels.
FIXTURE = (
    Case("same-tier", "base", "Tính 7 + 5.", rating(1)),
    Case("same-tier", "paraphrase", "Tổng của 7 và 5 bằng bao nhiêu?", rating(2)),
    Case("boundary", "base", "Giải phương trình 2x + 3 = 9.", rating(2)),
    Case("boundary", "paraphrase", "Tìm x sao cho hai lần x cộng 3 bằng 9.", rating(3)),
    Case("stable", "base", "Tính diện tích hình vuông cạnh 4 cm.", rating(3)),
    Case("stable", "paraphrase", "Một hình vuông có cạnh 4 cm; diện tích là bao nhiêu?", rating(3)),
    Case("error", "base", "Tính 3 nhân 6.", rating(1)),
    Case("error", "paraphrase", "Tích của 3 và 6 là bao nhiêu?", '{"difficulty":'),
)


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def validate_fixture(fixture):
    if not fixture:
        raise ValueError("Nonempty fixture required")
    keys = [(c.group_id, c.variant_id) for c in fixture]
    if any(not isinstance(c.group_id, str) or not c.group_id.strip() or
           c.variant_id not in VARIANTS or not isinstance(c.question, str) or
           not c.question.strip() or not isinstance(c.response, str) for c in fixture):
        raise ValueError("Invalid fixture fields")
    if len(set(keys)) != len(keys):
        raise ValueError("Duplicate group/variant ID")
    for group in {c.group_id for c in fixture}:
        members = [c for c in fixture if c.group_id == group]
        if {c.variant_id for c in members} != set(VARIANTS):
            raise ValueError("Each group requires base and paraphrase")
        if members[0].question == members[1].question:
            raise ValueError("Paraphrase must change question wording")


class FakeFactory:
    """Exact-prompt keyed finite tape; repeated/unexpected calls are detectable."""

    def __init__(self, cases, metadata):
        self.remaining = {build_difficulty_prompt(c.question): c for c in cases}
        if len(self.remaining) != len(cases):
            raise ValueError("Questions must be unique within each variant")
        self.metadata = metadata
        self.calls = 0
        self.prompts = {}
        self.violations = []

    def __call__(self, tier):
        if tier != "flash":
            self.violations.append("unexpected tier")
            raise AssertionError("No solver/client dispatch allowed")

        def generate(prompt):
            if prompt not in self.remaining:
                self.violations.append("unexpected or exhausted prompt")
                raise AssertionError("Finite tape exhausted or prompt mismatch")
            case = self.remaining.pop(prompt)
            self.calls += 1
            self.prompts[case.group_id] = prompt
            return {"text": case.response, **self.metadata[case.group_id]}

        return SimpleNamespace(generate=generate)


def run_example(fixture=FIXTURE, metadata=None):
    fixture = tuple(fixture)
    validate_fixture(fixture)
    groups = sorted({c.group_id for c in fixture})
    if metadata is None:
        # Group-keyed schedule is identical in both wording conditions.
        metadata = {g: {"input_tokens": 10 + i, "output_tokens": 2,
                        "thinking_tokens": 0, "latency_s": 0.01 * (i + 1),
                        "cost_usd": None} for i, g in enumerate(groups)}
    if set(metadata) != set(groups) or any(set(v) - set(MEASUREMENTS) for v in metadata.values()):
        raise ValueError("Metadata must match group IDs and contain measurements only")
    before_metadata = canonical_hash(metadata)
    rows, overhead = [], []
    calls = 0
    for variant in VARIANTS:
        cases = [c for c in fixture if c.variant_id == variant]
        factory = FakeFactory(cases, metadata)
        router = LLMRouter(client_factory=factory, examples=FEW_SHOT_EXAMPLES)
        tiers, observations = router.route_with_telemetry([c.question for c in cases], THRESHOLD)
        if factory.remaining or factory.violations or factory.calls != len(cases):
            raise AssertionError("Finite tape contract violated")
        calls += factory.calls
        for case, tier, observation in zip(cases, tiers, observations, strict=True):
            status = "client_error" if observation["error"] else (
                "parse_error" if observation["parse_error"] else "ok")
            rows.append({"group_id": case.group_id, "variant_id": variant,
                         "question": case.question, "chosen_tier": tier,
                         "status": status, "fallback": status != "ok",
                         "prompt_sha256": canonical_hash(factory.prompts[case.group_id]),
                         **observation})
        for field in MEASUREMENTS:
            known = [o[field] for o in observations if o[field] is not None]
            overhead.append({"variant_id": variant, "measurement": field,
                             "known_count": len(known), "unknown_count": len(cases) - len(known),
                             "known_subtotal": sum(known) if known else None,
                             "strict_total": sum(known) if len(known) == len(cases) else None})
    rows.sort(key=lambda r: (r["group_id"], r["variant_id"]))
    indexed = {(r["group_id"], r["variant_id"]): r for r in rows}
    pairs = []
    for group in groups:
        base, paraphrase = (indexed[group, v] for v in VARIANTS)
        valid = base["status"] == paraphrase["status"] == "ok"
        pairs.append({"group_id": group, "valid_pair": valid,
                      "difficulty_changed": base["difficulty"] != paraphrase["difficulty"] if valid else None,
                      "tier_changed": base["chosen_tier"] != paraphrase["chosen_tier"] if valid else None,
                      "fallback_rows": sum(r["fallback"] for r in (base, paraphrase))})
    canonical = [asdict(c) for c in sorted(fixture, key=lambda c: (c.group_id, c.variant_id))]
    if canonical_hash(metadata) != before_metadata:
        raise AssertionError("Input metadata mutated")
    return {"observations": pd.DataFrame(rows, dtype=object),
            "pairs": pd.DataFrame(pairs, dtype=object),
            "overhead": pd.DataFrame(overhead, dtype=object),
            "summary": {"groups": len(groups), "rows": len(rows),
                        "valid_pairs": sum(p["valid_pair"] for p in pairs),
                        "difficulty_changes": sum(p["difficulty_changed"] is True for p in pairs),
                        "tier_changes": sum(p["tier_changed"] is True for p in pairs),
                        "fallback_rows": sum(r["fallback"] for r in rows),
                        "excluded_pairs": sum(not p["valid_pair"] for p in pairs)},
            "metadata": {"input_sha256": canonical_hash(canonical),
                         "group_identity_sha256": canonical_hash([
                             {k: c[k] for k in ("group_id", "variant_id", "question")} for c in canonical]),
                         "schedule_sha256": before_metadata,
                         "few_shot_sha256": canonical_hash(FEW_SHOT_EXAMPLES),
                         "threshold": THRESHOLD, "generation_calls": calls,
                         "live_calls": 0, "solver_calls": 0, "real_overhead": None,
                         "real_paraphrase_robustness": None,
                         "scope": "synthetic prescribed responses; tool sensitivity only"}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    for name, value in run_example().items():
        payload = value.to_dict("records") if isinstance(value, pd.DataFrame) else value
        text = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        print(name, text)
        if args.output_dir:
            args.output_dir.mkdir(parents=True, exist_ok=True)
            (args.output_dir / f"{name}.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
