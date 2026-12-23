"""Synthetic response faults only: not real judge scores or Tutor quality evidence."""
from copy import deepcopy
import json

import pytest

from eval import tutor_judge_replay as replay
from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_review_packet import build_tutor_review_packet


GOOD_SCORES = dict.fromkeys(RUBRIC_CRITERIA, 3)
GOOD_TEXT = json.dumps({**GOOD_SCORES, "rationale": "synthetic fixture"})
BAD_TEXTS = [
    "", " \n\t", "not JSON",
    json.dumps(dict.fromkeys(RUBRIC_CRITERIA, 6)),
]
FAULT_IDS = [
    "empty", "whitespace", "malformed-json",
    "out-of-range-score",
]


def run_responses(responses):
    packet = build_tutor_review_packet([
        {"config": "C3", "id": f"{index:03d}", "mode": "hint",
         "question": "Tính 2+3", "response": "Hãy cộng hai số.", "gold_answer": "5"}
        for index in range(len(responses))
    ], rubric_version="week05-v1")
    original = deepcopy(packet)
    client = replay.FixtureJudgeClient({
        replay.replay_identity(item): response
        for item, response in zip(packet["items"], responses)
    })
    result = replay.replay_tutor_judge(packet, client=client, reference=original)
    assert packet == original
    assert result["total"] == result["success"] + result["error"] == len(responses)
    assert len(client.calls) == len(responses)
    assert result["reviewer_kind"] == "fixture"
    assert result["usage"] is None and result["cost"] is None
    assert result["packet_hash"] == packet["packet_hash"]
    for item, call, record in zip(packet["items"], client.calls, result["records"]):
        identity = replay.replay_identity(item)
        assert call["identity"] == identity
        assert tuple(record[key] for key in ("config", "id", "mode", "payload_hash")) == identity
        assert record["packet_hash"] == packet["packet_hash"]
        assert record["rubric_version"] == "week05-v1"
        assert record["reviewer_kind"] == "fixture"
        assert record["review_status"] == "not_reviewed"
        if record["status"] == "error":
            assert record["scores"] is None and record["rationale"] is None
        else:
            assert record["status"] == "success" and record["error"] is None
            assert record["scores"] == GOOD_SCORES
    return result


@pytest.mark.parametrize("text", BAD_TEXTS, ids=FAULT_IDS)
def test_wrong_response_text_is_isolated_between_successes(text):
    result = run_responses([
        replay.FixtureResponse(GOOD_TEXT), replay.FixtureResponse(text),
        replay.FixtureResponse(GOOD_TEXT),
    ])
    assert (result["total"], result["success"], result["error"]) == (3, 2, 1)
    assert [row["error"] for row in result["records"]] == [None, "invalid_rubric_response", None]


def test_mixed_fault_packet_does_not_lose_items():
    result = run_responses([
        replay.FixtureResponse(GOOD_TEXT),
        *(replay.FixtureResponse(text) for text in BAD_TEXTS),
        replay.FixtureResponse(GOOD_TEXT, "PRIVATE fixture failure body"),
        replay.FixtureResponse(GOOD_TEXT),
    ])
    assert (result["total"], result["success"], result["error"]) == (7, 2, 5)
    assert [row["status"] for row in result["records"]] == ["success"] + ["error"] * 5 + ["success"]
    assert result["records"][-2]["error"] == "response_error"
    assert "PRIVATE" not in json.dumps(result)


@pytest.mark.parametrize("error", ["PRIVATE failure", ""])
def test_any_present_error_takes_precedence_over_valid_scores(error, monkeypatch):
    parser = replay.parse_llm_judge_response
    parsed = []

    def spy(text):
        parsed.append(text)
        return parser(text)

    monkeypatch.setattr(replay, "parse_llm_judge_response", spy)
    result = run_responses([
        replay.FixtureResponse(GOOD_TEXT), replay.FixtureResponse(GOOD_TEXT, error),
        replay.FixtureResponse(GOOD_TEXT),
    ])
    assert parsed == [GOOD_TEXT, GOOD_TEXT]
    assert result["records"][1]["error"] == "response_error"
    assert (result["total"], result["success"], result["error"]) == (3, 2, 1)
    assert "PRIVATE" not in json.dumps(result)


def test_unexpected_parser_bug_is_not_swallowed(monkeypatch):
    def broken_parser(_text):
        raise RuntimeError("synthetic programming bug")

    monkeypatch.setattr(replay, "parse_llm_judge_response", broken_parser)
    with pytest.raises(RuntimeError, match="synthetic programming bug"):
        run_responses([replay.FixtureResponse(GOOD_TEXT)])
