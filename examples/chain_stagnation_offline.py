"""Frozen synthetic schedules; no client, credentials, randomness or live inference."""
from __future__ import annotations

import json

from eval.chain_stagnation import summarize_chain_stagnation

SCHEDULE = (("repeat", ("A", "A")), ("return", ("A", "B", "A")),
            ("changing", ("A", "B", "C")), ("unobserved", (None, "")))


def synthetic_records() -> list[dict]:
    records = []
    for identity, solutions in SCHEDULE:
        traces = [{"step": "analyze", "attempt": 1, "text": "PRIVATE_ANALYZE"}]
        for attempt, solution in enumerate(solutions, 1):
            traces.extend([
                {"step": "solve", "attempt": attempt, "text": solution},
                {"step": "verify", "attempt": attempt, "text": "PRIVATE_VERIFY",
                 "parsed_json": {"hop_le": attempt == len(solutions)}},
            ])
        records.append({"id": identity, "split": "val", "config": "C2",
                        "final_text": "PRIVATE_FINAL", "traces": traces,
                        "verify_loops": len(solutions), "total_calls": len(traces)})
    return records


def run_example() -> dict:
    records = json.loads(json.dumps(synthetic_records(), allow_nan=False))
    report = summarize_chain_stagnation(records)
    assert json.loads(json.dumps(report, allow_nan=False)) == report
    return report


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
