"""Synthetic fixture snapshot/lifecycle checks, not real Tutor ratings."""
from copy import deepcopy
import json

import pytest

from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_judge_replay import (
    FixtureJudgeClient, FixtureResponse, replay_identity, replay_tutor_judge,
)
from eval.tutor_review_packet import (
    build_tutor_review_packet, validate_tutor_review_packet,
)


def make_packet():
    packet = build_tutor_review_packet([
        {"config": "synthetic-snapshot", "id": f"{index:03d}",
         "mode": "hint" if index % 2 else "full",
         "question": "Tính 2 + 3", "response": f"Synthetic response {index}",
         "gold_answer": "5"}
        for index in range(5)
    ], rubric_version="week05-v1")
    assert validate_tutor_review_packet(packet)["n_not_reviewed"] == 5
    return packet


def response(score):
    return FixtureResponse(json.dumps(dict.fromkeys(RUBRIC_CRITERIA, score)))


def identities(packet):
    return [replay_identity(item) for item in packet["items"]]


def assert_unchanged(packet, original, schedule, schedule_before):
    assert packet == original
    assert schedule == schedule_before
    validate_tutor_review_packet(packet, reference=original)


@pytest.mark.parametrize("mutation", ["replace", "add", "delete", "combined"])
def test_constructor_locks_schedule_before_caller_mapping_mutation(mutation):
    packet = make_packet()
    original = deepcopy(packet)
    keys = identities(packet)
    schedule = {key: response(index + 1) for index, key in enumerate(keys[:-1])}
    locked_schedule = dict(schedule)
    client = FixtureJudgeClient(schedule)
    expected = replay_tutor_judge(packet, client=FixtureJudgeClient(locked_schedule))

    if mutation in ("replace", "combined"):
        schedule[keys[0]] = response(5)
    if mutation in ("add", "combined"):
        schedule[keys[-1]] = response(5)
    if mutation in ("delete", "combined"):
        del schedule[keys[1]]
    caller_state_before_replay = dict(schedule)

    actual = replay_tutor_judge(packet, client=client, reference=original)
    assert actual == expected
    assert (actual["total"], actual["success"], actual["error"]) == (5, 4, 1)
    assert [call["identity"] for call in client.calls] == keys
    assert locked_schedule == {key: response(index + 1)
                               for index, key in enumerate(keys[:-1])}
    assert_unchanged(packet, original, schedule, caller_state_before_replay)


def test_independent_clients_and_repeated_replay_have_equal_results_private_calls():
    packet = make_packet()
    original = deepcopy(packet)
    keys = identities(packet)
    schedule = {key: response(index + 1) for index, key in enumerate(keys)}
    schedule_before = deepcopy(schedule)
    first, second = FixtureJudgeClient(schedule), FixtureJudgeClient(schedule)
    assert first.calls == second.calls == []
    assert first.calls is not second.calls

    first_result = replay_tutor_judge(packet, client=first)
    first_calls = deepcopy(first.calls)
    assert second.calls == []
    second_result = replay_tutor_judge(packet, client=second)
    # Whole-result equality includes records AND every summary/telemetry field.
    assert second_result == first_result
    assert first.calls == first_calls
    assert second.calls == first_calls
    assert first.calls[0] is not second.calls[0]

    second_calls = deepcopy(second.calls)
    assert replay_tutor_judge(packet, client=first) == first_result
    assert first.calls == first_calls + first_calls
    assert second.calls == second_calls
    # Public call-history containers must not alias across instances either.
    first.calls[0]["prompt"] = "synthetic caller edit"
    assert second.calls == second_calls
    fresh = FixtureJudgeClient(schedule)
    assert fresh.calls == []
    assert replay_tutor_judge(packet, client=fresh) == first_result
    assert_unchanged(packet, original, schedule, schedule_before)


def test_mixed_failures_preserve_every_item_and_redact_bodies():
    packet = make_packet()
    original = deepcopy(packet)
    keys = identities(packet)
    exception_marker = "FAKE_SECRET_AP572_EXCEPTION"
    error_marker = "FAKE_SECRET_AP572_RESPONSE_ERROR"
    schedule = {
        keys[0]: response(1),
        keys[1]: FixtureResponse(text=error_marker, error=error_marker),
        keys[2]: RuntimeError(exception_marker),
        # keys[3] deliberately missing; a valid item MUST follow every failure.
        keys[4]: response(5),
    }
    schedule_before = dict(schedule)
    exception_args_before = deepcopy(schedule[keys[2]].args)
    first, second = FixtureJudgeClient(schedule), FixtureJudgeClient(schedule)
    result = replay_tutor_judge(packet, client=first, reference=original)
    first_calls = deepcopy(first.calls)
    assert replay_tutor_judge(packet, client=second) == result
    assert first.calls == first_calls
    assert (result["total"], result["success"], result["error"]) == (5, 2, 3)
    assert result["total"] == result["success"] + result["error"]
    assert len(result["records"]) == len(first.calls) == len(second.calls) == 5
    assert [call["identity"] for call in first.calls] == keys
    assert [(row["config"], row["id"], row["mode"], row["payload_hash"])
            for row in result["records"]] == keys
    assert [row["error"] for row in result["records"]] == [
        None, "response_error", "client_exception", "client_exception", None,
    ]
    assert result["records"][-1]["scores"] == dict.fromkeys(RUBRIC_CRITERIA, 5)
    assert result["reviewer_kind"] == "fixture"
    assert result["usage"] is None and result["cost"] is None
    for row in result["records"]:
        assert row["reviewer_kind"] == "fixture"
        assert row["review_status"] == "not_reviewed"
        if row["status"] == "error":
            assert row["scores"] is None and row["rationale"] is None
    serialized = json.dumps(result, ensure_ascii=False)
    assert exception_marker not in serialized
    assert error_marker not in serialized
    assert schedule[keys[2]].args == exception_args_before
    assert schedule[keys[2]].__traceback__ is None
    assert_unchanged(packet, original, schedule, schedule_before)
