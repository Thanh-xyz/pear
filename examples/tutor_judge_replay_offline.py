"""Synthetic offline functional check only; no model inference or human review."""
from __future__ import annotations

import json

from eval.tutor_judge_replay import (
    FixtureJudgeClient, FixtureResponse, replay_identity, replay_tutor_judge,
)
from eval.tutor_review_packet import build_tutor_review_packet


def run_example() -> dict:
    packet = build_tutor_review_packet([
        {"config": "C3", "id": "001", "mode": mode,
         "question": "Tính 2 + 3", "response": response, "gold_answer": "5"}
        for mode, response in (("full", "2 + 3 = 5."), ("hint", "Hãy đếm thêm ba từ hai."))
    ], rubric_version="week05-v1")
    # Identity-bound fixed responses, not a positional queue or real ratings.
    responses = {
        replay_identity(item): FixtureResponse(json.dumps({
            "correctness": 3, "clarity": 3, "pedagogy": 3, "natural_vi": 3,
            "rationale": "Synthetic fixture only; not a quality judgment.",
        })) for item in packet["items"]
    }
    return replay_tutor_judge(packet, client=FixtureJudgeClient(responses))


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2))
