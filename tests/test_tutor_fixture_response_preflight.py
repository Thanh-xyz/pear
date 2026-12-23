"""AP554: synthetic offline schedule validation, not actual Tutor scoring."""
import json

import pytest

from eval import tutor_judge_replay as replay
from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_review_packet import build_tutor_review_packet


class NoCoercion:
    def __bool__(self):
        raise AssertionError("must not truth-test payload")

    def __str__(self):
        raise AssertionError("must not stringify payload")

    def __repr__(self):
        raise AssertionError("must not represent payload")

    def __deepcopy__(self, memo):
        raise AssertionError("must validate before copying payload")


GOOD_TEXT = json.dumps(dict.fromkeys(RUBRIC_CRITERIA, 3))
FIRST = ("C3", "001", "hint", "a" * 64)
LAST = ("C3", "002", "hint", "b" * 64)


@pytest.mark.parametrize("field", ["text", "error"])
@pytest.mark.parametrize("kind", ["none", "list", "bytes", "int", "float", "bool",
                                  "dict", "object"])
def test_bad_last_payload_fails_at_constructor(field, kind, monkeypatch):
    if field == "error" and kind == "none":
        pytest.skip("None is a valid error value")
    bad = {"none": None, "list": ["PRIVATE"], "bytes": b"PRIVATE", "int": 5,
           "float": 2.5, "bool": False, "dict": {"PRIVATE": 1},
           "object": NoCoercion()}[kind]
    values = {"text": GOOD_TEXT, "error": None, field: bad}
    schedule = {FIRST: replay.FixtureResponse(GOOD_TEXT),
                LAST: replay.FixtureResponse(**values)}

    def forbidden(*args, **kwargs):
        pytest.fail("No replay or parsing before constructor validation")

    monkeypatch.setattr(replay.FixtureJudgeClient, "generate", forbidden)
    monkeypatch.setattr(replay, "parse_llm_judge_response", forbidden)
    with pytest.raises(ValueError) as caught:
        replay.FixtureJudgeClient(schedule)
    expected = ("FixtureResponse.text must be str" if field == "text"
                else "FixtureResponse.error must be str or None")
    assert str(caught.value) == expected
    assert "PRIVATE" not in str(caught.value)


def test_valid_schedule_errors_and_fixture_provenance():
    packet = build_tutor_review_packet([
        {"config": "C3", "id": str(index), "mode": "hint", "question": "2+3?",
         "response": "Synthetic hint", "gold_answer": "5"}
        for index in range(4)
    ], rubric_version="week05-v1")
    responses = [replay.FixtureResponse(GOOD_TEXT), replay.FixtureResponse(""),
                 replay.FixtureResponse(GOOD_TEXT, ""), RuntimeError("PRIVATE")]
    client = replay.FixtureJudgeClient(dict(zip(
        map(replay.replay_identity, packet["items"]), responses)))
    result = replay.replay_tutor_judge(packet, client=client)
    assert (result["total"], result["success"], result["error"]) == (4, 1, 3)
    assert [row["error"] for row in result["records"]] == [
        None, "invalid_rubric_response", "response_error", "client_exception"]
    assert result["usage"] is None and result["cost"] is None
    assert result["reviewer_kind"] == "fixture"
    for record in result["records"]:
        assert record["reviewer_kind"] == "fixture"
        assert record["review_status"] == "not_reviewed"
    assert "PRIVATE" not in json.dumps(result)


def test_empty_schedule_stays_valid():
    client = replay.FixtureJudgeClient({})
    assert client.calls == []
    packet = build_tutor_review_packet([], rubric_version="week05-v1")
    result = replay.replay_tutor_judge(packet, client=client)
    assert result["total"] == 0
    assert result["records"] == []
    assert result["usage"] is None and result["cost"] is None


def test_source_response_and_exception_are_isolated_by_copy():
    response = replay.FixtureResponse(GOOD_TEXT)
    details = ["original"]
    schedule = {FIRST: response, LAST: RuntimeError(details)}
    client = replay.FixtureJudgeClient(schedule)
    schedule.clear()
    object.__setattr__(response, "text", None)
    details.append("changed")
    assert client.generate(FIRST, "synthetic prompt").text == GOOD_TEXT
    with pytest.raises(RuntimeError) as caught:
        client.generate(LAST, "synthetic prompt")
    assert caught.value.args == (["original"],)
