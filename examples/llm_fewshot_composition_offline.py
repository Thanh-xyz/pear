"""Locked synthetic six-shot composition replay; no live client or data access."""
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

from examples.llm_fewshot_count_offline import digest
from eval.llm_router_examples import validate_examples
from src.routers.llm_router import LLMRouter, build_difficulty_prompt

SEED = 528  # Identifier only: fixture is explicit, no random sampling.
THRESHOLD = 0.5
EXAMPLES = tuple(
    {"id": f"composition-train-{i}", "group_id": f"train-group-{i}",
     "question": f"Synthetic composition training item {i}: count {i} circles.",
     "difficulty": rating, "reason": "Locked synthetic rating, not reviewed gold.",
     "split": "train", "source": "synthetic/AP528/v1", "review_status": "not_reviewed"}
    for i, rating in enumerate((1, 2, 3, 3, 4, 5, 1, 2), 1)
)
# One-based positions 4 and 6 are replaced. All other positions are fixed;
# no permutation, count sweep, or relabeling of an existing record is performed.
COMPOSITIONS = {"balanced_222": (0, 1, 2, 3, 4, 5),
                "easy_heavy_411": (0, 1, 2, 6, 4, 7)}
QUERIES = tuple(
    {"id": f"composition-eval-{name}", "group_id": f"eval-group-{name}",
     "question": f"Synthetic composition evaluation: count {name} squares.",
     "split": "eval", "source": "synthetic/AP528/v1", "review_status": "not_reviewed"}
    for name in ("within", "cross", "broken", "client", "recovered", "stable")
)
SCHEDULE = {
    name: {q["id"]: ({"text": "invalid JSON"} if value == "parse" else
                    {"text": '{"difficulty": 1}', "error": "fixture_client_error"}
                    if value == "client" else {"text": json.dumps({"difficulty": value})})
           for q, value in zip(QUERIES, ratings, strict=True)}
    for name, ratings in zip(COMPOSITIONS,
                            ((1, 3, 4, "client", "parse", 5),
                             (2, 4, "parse", "client", 5, 5)), strict=True)
}


def manifest_entry(record):
    return {**deepcopy(record), "record_sha256": digest(record),
            "question_sha256": sha256(record["question"].encode()).hexdigest()}


def validate_panel(train, panel):
    """Fixture isolation guard, not a replacement for production dataset audit."""
    if not panel:
        raise ValueError("empty evaluation panel")
    for field in ("id", "question", "group_id"):
        values = [r[field] for r in (*train, *panel)]
        if len(values) != len(set(values)):
            raise ValueError(f"duplicate/overlapping {field}")
    if any(e["split"] != "train" for e in train):
        raise ValueError("non-train example")
    if {q["id"]: q for q in panel} != {q["id"]: q for q in QUERIES}:
        raise ValueError("panel must be the locked fixture, optionally reordered")


class ScheduledClient:
    def __init__(self, composition):
        if composition not in COMPOSITIONS:
            raise ValueError("unregistered composition")
        self.composition = composition
        self.examples = [EXAMPLES[i] for i in COMPOSITIONS[composition]]
        self.by_prompt = {build_difficulty_prompt(q["question"], examples=self.examples): q
                          for q in QUERIES}
        self.ledger = []

    def generate(self, prompt):
        if prompt not in self.by_prompt:
            raise ValueError("prompt differs from locked composition/config/panel")
        question = self.by_prompt[prompt]
        response = {**deepcopy(SCHEDULE[self.composition][question["id"]]),
                    "latency_s": None, "cost_usd": None, "input_tokens": None,
                    "output_tokens": None, "thinking_tokens": None,
                    "extra": {"usage_missing": True}}
        self.ledger.append({"composition": self.composition, "id": question["id"],
                            "prompt": prompt, "prompt_sha256": sha256(prompt.encode()).hexdigest(),
                            "example_count": len(self.examples),
                            "example_ids": [e["id"] for e in self.examples],
                            "response": deepcopy(response)})
        return response


def run_experiment(*, panel=QUERIES):
    """Fixed response schedule keyed by ID; only presentation follows panel order."""
    before = digest([EXAMPLES, QUERIES, COMPOSITIONS, SCHEDULE, panel])
    train, evaluation = deepcopy(EXAMPLES), deepcopy(tuple(panel))
    validate_panel(train, evaluation)
    rows, ledger, audits = [], [], {}
    for name, indices in COMPOSITIONS.items():
        selected = [train[i] for i in indices]
        audits[name] = validate_examples(train, selected, snapshot={
            "snapshot_id": "synthetic/AP528/v1", "sha256": digest(train)})
        client = ScheduledClient(name)
        router = LLMRouter(examples=selected, router_tier="flash", client_factory=lambda tier: client)
        tiers, telemetry = router.route_with_telemetry(
            [q["question"] for q in evaluation], threshold=THRESHOLD)
        assert len(client.ledger) == len(telemetry) == len(evaluation)
        for q, tier, observation, call in zip(evaluation, tiers, telemetry, client.ledger, strict=True):
            assert q["id"] == call["id"]
            rows.append({"composition": name, "id": q["id"], "tier": tier,
                         "fallback": bool(observation["parse_error"] or observation["error"]),
                         **observation})
        ledger.extend(client.ledger)
    # Pair by ID explicitly, never by positional zip across experiment arms.
    baseline = {r["id"]: r for r in rows if r["composition"] == "balanced_222"}
    paired = []
    for row in rows:
        if row["composition"] == "balanced_222":
            continue
        base = baseline[row["id"]]
        valid = base["difficulty"] is not None and row["difficulty"] is not None
        paired.append({"id": row["id"], "baseline_difficulty": base["difficulty"],
                       "difficulty": row["difficulty"], "difficulty_comparable": valid,
                       "difficulty_changed": row["difficulty"] != base["difficulty"] if valid else None,
                       "baseline_tier": base["tier"], "tier": row["tier"],
                       "tier_changed": row["tier"] != base["tier"],
                       "baseline_fallback": base["fallback"], "fallback": row["fallback"],
                       "fallback_changed": row["fallback"] != base["fallback"]})
    replacements = [{"position": pos + 1, "baseline_id": train[a]["id"],
                     "replacement_id": train[b]["id"]}
                    for pos, (a, b) in enumerate(zip(*COMPOSITIONS.values(), strict=True)) if a != b]
    assert digest([EXAMPLES, QUERIES, COMPOSITIONS, SCHEDULE, panel]) == before
    return {"synthetic_only": True, "seed": SEED, "random_sampling": False,
            "threshold": THRESHOLD, "router_tier": "flash", "example_count": 6,
            "fixture_sha256": digest([EXAMPLES, QUERIES, COMPOSITIONS, SCHEDULE]),
            "schedule_sha256": digest(SCHEDULE), "panel_sha256": digest(QUERIES),
            "manifest": {"train": [manifest_entry(e) for e in train],
                         "eval": [manifest_entry(q) for q in QUERIES],
                         "example_ids_by_composition": {name: [train[i]["id"] for i in indices]
                                                       for name, indices in COMPOSITIONS.items()},
                         "replacements": replacements},
            "audits": audits, "observations": rows, "paired": paired, "ledger": ledger,
            "overhead_semantics": "All latency/usage/cost unknown; no live measurement."}


def comparison_summary(result):
    paired = pd.DataFrame(result["paired"], dtype=object)
    valid = paired[paired.difficulty_comparable.astype(bool)]
    return pd.DataFrame([
        {"metric": "difficulty changed (both valid)", "changed": int(valid.difficulty_changed.sum()),
         "denominator": len(valid)},
        {"metric": "tier changed (all pairs)", "changed": int(paired.tier_changed.sum()),
         "denominator": len(paired)},
        {"metric": "fallback changed (all pairs)", "changed": int(paired.fallback_changed.sum()),
         "denominator": len(paired)}])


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
