"""Synthetic, single-batch difficulty threshold replay; never uses a live client.

Run with: .venv/bin/python -m examples.llm_router_threshold_replay_offline
Scores are uncalibrated heuristics, not measured correctness probabilities.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from types import SimpleNamespace

import pandas as pd

from src.routers.base import validate_threshold
from src.routers.llm_router import LLMRouter, difficulty_to_proba, difficulty_to_tier


@dataclass(frozen=True)
class Reply:
    id: str
    question: str
    text: str
    client_failure: bool = False


FIXTURE = tuple(
    Reply(f"syn-{d:03}", f"Synthetic question {d}", json.dumps({"difficulty": d}))
    for d in range(1, 6)
) + (
    Reply("syn-006", "Synthetic malformed JSON", '{"difficulty":'),
    Reply("syn-007", "Synthetic client failure", "", True),
)
THRESHOLDS = (0.0, 0.25, 0.5, 0.75, 1.0)


def fixture_hash(fixture=FIXTURE):
    """Order-sensitive SHA-256 of canonical UTF-8 synthetic input/reply records."""
    payload = json.dumps([asdict(row) for row in fixture], sort_keys=True,
                         ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class FakeFactory:
    """Finite fake response tape: counts generate invocations, even failures."""

    def __init__(self, fixture):
        self.fixture = tuple(fixture)
        self.calls = 0

    def __call__(self, tier):
        def generate(prompt):
            if self.calls >= len(self.fixture):
                raise AssertionError("Synthetic response tape exhausted")
            row = self.fixture[self.calls]
            self.calls += 1
            if not prompt.endswith(row.question):
                raise AssertionError("Synthetic question order changed")
            if row.client_failure:
                raise TimeoutError("synthetic failure")
            # Deliberately absent usage, cost and provider latency remain null.
            return {"text": row.text}
        return SimpleNamespace(generate=generate)


@dataclass(frozen=True)
class LockedBatch:
    ids: tuple[str, ...]
    observations_json: str
    telemetry_json: str
    original_tiers: tuple[int, ...]
    generation_calls: int
    fixture_sha256: str


def collect_batch(fixture=FIXTURE):
    """Exactly one rating attempt per row, at a verification-only threshold 0.5."""
    fixture = tuple(fixture)
    ids = tuple(row.id for row in fixture)
    if any(not isinstance(id_, str) or not id_.strip() for id_ in ids) or len(set(ids)) != len(ids):
        raise ValueError("Fixture IDs must be unique nonempty strings")
    factory = FakeFactory(fixture)
    router = LLMRouter(client_factory=factory, examples=())
    tiers, observations = router.route_with_telemetry([r.question for r in fixture], 0.5)
    if factory.calls != len(fixture):
        raise AssertionError("Expected one generation attempt per fixture row")
    return LockedBatch(ids, json.dumps(observations), json.dumps(router.telemetry_summary()),
                       tuple(tiers), factory.calls, fixture_hash(fixture))


def threshold_column(threshold):
    return f"tier_threshold_{validate_threshold(threshold)!r}"


def replay_batch(batch, thresholds=THRESHOLDS):
    """Pure replay: no client, prompt, generation, or telemetry accumulation.

    Select the cheapest tier whose heuristic score >= threshold; otherwise Pro.
    Rating failures override eligibility, including at threshold zero.
    """
    thresholds = tuple(validate_threshold(t) for t in thresholds)
    if not thresholds or len(set(thresholds)) != len(thresholds):
        raise ValueError("Provide at least one distinct valid threshold")
    observations = json.loads(batch.observations_json)
    columns = ["id", "difficulty", "fallback", "parse_error", "client_error", "tier_fixed"]
    columns += [threshold_column(t) for t in thresholds]
    rows = []
    for id_, observation in zip(batch.ids, observations, strict=True):
        difficulty = observation["difficulty"]
        fallback = difficulty is None or observation["parse_error"] or observation["error"] is not None
        row = dict(id=id_, difficulty=difficulty, fallback=fallback,
                   parse_error=observation["parse_error"], client_error=observation["error"],
                   tier_fixed=difficulty_to_tier(difficulty))
        for threshold in thresholds:
            scores = difficulty_to_proba(difficulty)
            row[threshold_column(threshold)] = (2 if fallback else next(
                (tier for tier, score in enumerate(scores) if score >= threshold), 2))
        rows.append(row)
    # Object dtype preserves missing difficulty as None rather than float NaN.
    return pd.DataFrame(rows, columns=columns, dtype=object)


def run_example():
    batch = collect_batch()
    table = replay_batch(batch)
    if table[threshold_column(0.5)].tolist() != list(batch.original_tiers):
        raise AssertionError("Replay disagrees with original route_with_telemetry batch")
    return {"table": table, "fixture_sha256": batch.fixture_sha256,
            "generation_calls": batch.generation_calls, "replay_generation_calls": 0,
            "thresholds": THRESHOLDS, "router_telemetry_original_batch": json.loads(batch.telemetry_json),
            "scores": "uncalibrated heuristic; synthetic only"}


if __name__ == "__main__":
    result = run_example()
    print(result.pop("table").to_string(index=False))
    print(json.dumps(result, indent=2, ensure_ascii=False))
