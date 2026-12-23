"""AP321: fixed-tape stopping selection witness, never a live benchmark.

Run from repository root with ``.venv/bin/python -m examples.chain_stopping_selection_offline``.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from types import MappingProxyType

import pandas as pd

from src.chains.chain import run_chain


@dataclass(frozen=True)
class Case:
    id: str
    difficulty: str
    answers: tuple[str, ...]
    verdicts: tuple[bool, ...]
    # Analyze, Solve1, Verify1, Solve2, Verify2; synthetic seconds only.
    latency: tuple[float | None, ...] = (1., 2., 1., 2., 1.)


TAPE = (
    Case("easy-a", "easy", ("ea1", "ea2"), (True, True)),
    Case("easy-b", "easy", ("eb1", "eb2"), (True, True)),
    Case("hard-rescue", "hard", ("hr1", "hr2"), (False, True)),
    Case("hard-stuck-a", "hard", ("ha1", "ha2"), (False, False)),
    Case("hard-stuck-b", "hard", ("hb1", "hb2"), (False, False)),
    Case("hard-unknown", "hard", ("hu1", "hu2"), (False, False)),
)
# Separate locked answer oracle: never visible to the client or stopping logic.
ORACLE = MappingProxyType({
    "ea1": True, "ea2": True, "eb1": True, "eb2": True,
    "hr1": False, "hr2": True, "ha1": False, "ha2": False,
    "hb1": False, "hb2": False, "hu1": None, "hu2": None,
})
BUDGETS = (0, 1)  # retries, not total Verify rounds


def strict_sum(values):
    return None if any(v is None for v in values) else sum(values)


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class TapeClient:
    """Fresh cursor per ID/budget; neither oracle nor budget is supplied here."""

    def __init__(self, case):
        analysis = json.dumps({"dang_bai": "synthetic", "kien_thuc": ["fixed"],
                               "ke_hoach": ["replay"]})
        self.schedule = [("analyze", analysis, case.latency[0])]
        for i, (answer, verdict) in enumerate(zip(case.answers, case.verdicts)):
            self.schedule.extend([
                ("solve", answer, case.latency[1 + 2*i]),
                ("verify", json.dumps({"hop_le": verdict, "loi": "fixed feedback"}),
                 case.latency[2 + 2*i]),
            ])
        self.ledger = []

    def generate(self, prompt):
        step, text, latency = self.schedule[len(self.ledger)]
        response = {"text": text, "latency_s": latency, "cost_usd": None}
        self.ledger.append({"step": step, "prompt": prompt, "response": response})
        return response


def observed_table(rows):
    """Keep every ID, including ungraded answers and unknown latency."""
    tables = []
    frame = pd.DataFrame(rows)
    for (budget, loops), group in frame.groupby(["budget", "verify_loops"], sort=True):
        records = group.to_dict("records")
        known = [r["correct"] for r in records if type(r["correct"]) is bool]
        latencies = [r["latency_s"] for r in rows
                     if r["budget"] == budget and r["verify_loops"] == loops]
        tables.append({
            "budget": int(budget), "verify_loops": int(loops),
            "ids": sorted(group["id"].tolist()), "n": len(group),
            "correctness_known": len(known), "correctness_unknown": len(group)-len(known),
            "correctness_coverage": len(known)/len(group),
            "accuracy": sum(known)/len(known) if known else None,
            "latency_known": sum(x is not None for x in latencies),
            "total_latency_s": strict_sum(latencies),
            "mean_latency_s": (strict_sum(latencies)/len(group)
                               if all(x is not None for x in latencies) else None),
            "cost_usd": None,
        })
    return tables


def run_example(cases=TAPE, oracle=ORACLE):
    if len({c.id for c in cases}) != len(cases):
        raise ValueError("duplicate synthetic ID")
    rows, runs = [], []
    for case in sorted(cases, key=lambda c: c.id):
        for budget in BUDGETS:
            client = TapeClient(case)
            result = run_chain("Synthetic item " + case.id, config="C2",
                               max_verify_retries=budget, client_factory=lambda tier: client).to_dict()
            # Post-hoc answer lookup, not Verify verdict scoring.
            correct = oracle.get(result["final_text"])
            rows.append({"id": case.id, "difficulty": case.difficulty, "budget": budget,
                         "verify_loops": result["verify_loops"], "correct": correct,
                         "latency_s": result["latency_s"], "total_calls": result["total_calls"]})
            runs.append({"id": case.id, "budget": budget, "result": result,
                         "ledger": client.ledger})
    pairs = []
    for case in sorted(cases, key=lambda c: c.id):
        low, high = [r for r in rows if r["id"] == case.id]
        complete = all(type(r["correct"]) is bool for r in (low, high))
        pairs.append({"id": case.id, "correct_0": low["correct"], "correct_1": high["correct"],
                      "correct_delta": int(high["correct"])-int(low["correct"]) if complete else None,
                      "latency_0_s": low["latency_s"], "latency_1_s": high["latency_s"],
                      "latency_delta_s": high["latency_s"]-low["latency_s"]
                      if all(r["latency_s"] is not None for r in (low, high)) else None})
    deltas = [p["correct_delta"] for p in pairs if p["correct_delta"] is not None]
    latency_deltas = [p["latency_delta_s"] for p in pairs]
    return {"rows": rows, "runs": runs, "observed": observed_table(rows), "paired": pairs,
            "paired_summary": {"n": len(pairs), "correctness_pairs": len(deltas),
                               "correctness_unknown_pairs": len(pairs)-len(deltas),
                               "accuracy_delta": sum(deltas)/len(deltas) if deltas else None,
                               "total_latency_delta_s": strict_sum(latency_deltas)},
            "histogram": [{"budget": r["budget"], "verify_loops": r["verify_loops"],
                           "n": r["n"], "ids": r["ids"]} for r in observed_table(rows)],
            "tape_sha256": fingerprint([c.__dict__ for c in sorted(cases, key=lambda c: c.id)]),
            "oracle_sha256": fingerprint(dict(oracle)),
            "interpretation": "Conditional means compare selected stopping groups, not causal effects. "
            "Paired budget contrasts describe only these locked synthetic IDs/tapes. "
            "Latency is synthetic tape time, not wall-clock; costs are unknown."}


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
