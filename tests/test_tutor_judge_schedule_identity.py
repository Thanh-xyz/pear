"""Synthetic schedule provenance checks; never model inference or real reviews."""
from collections import UserDict
import json
from types import MappingProxyType

import pytest

from eval import tutor_judge_replay as replay
from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_review_packet import build_tutor_review_packet


IDENTITY = ("C3", "001", "full", "a" * 64)
GOOD = replay.FixtureResponse(json.dumps(dict.fromkeys(RUBRIC_CRITERIA, 3)))


@pytest.mark.parametrize("responses", [None, [], [(IDENTITY, GOOD)], "", "pairs",
                                       iter([(IDENTITY, GOOD)]), {IDENTITY}])
def test_non_mapping_rejected(responses):
    with pytest.raises(TypeError, match="Mapping"):
        replay.FixtureJudgeClient(responses)


@pytest.mark.parametrize("identity", [
    "C3/001/full/hash", (), IDENTITY[:3], (*IDENTITY, "extra"),
    (None, *IDENTITY[1:]), (1, *IDENTITY[1:]), ("", *IDENTITY[1:]),
    (" \t", *IDENTITY[1:]),
    ("C3", 1, "full", IDENTITY[3]), ("C3", True, "full", IDENTITY[3]),
    ("C3", "", "full", IDENTITY[3]), ("C3", "\n\t", "full", IDENTITY[3]),
    ("C3", "001", None, IDENTITY[3]), ("C3", "001", 1, IDENTITY[3]),
    ("C3", "001", "FULL", IDENTITY[3]), ("C3", "001", "full ", IDENTITY[3]),
    ("C3", "001", "other", IDENTITY[3]),
    (*IDENTITY[:3], None), (*IDENTITY[:3], 1), (*IDENTITY[:3], b"a" * 64),
    (*IDENTITY[:3], "a" * 63), (*IDENTITY[:3], "a" * 65),
    (*IDENTITY[:3], "A" * 64), (*IDENTITY[:3], "g" * 64),
    (*IDENTITY[:3], "a" * 64 + "\n"), (*IDENTITY[:3], " " + "a" * 64),
])
def test_invalid_key_rejected_at_constructor_before_generate(identity, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Invalid schedule must fail before generate")
    monkeypatch.setattr(replay.FixtureJudgeClient, "generate", forbidden)
    with pytest.raises(ValueError, match="Identity"):
        replay.FixtureJudgeClient({IDENTITY: GOOD, identity: GOOD})


class NoTruthMapping(UserDict):
    def __bool__(self):
        raise AssertionError("Mapping truthiness must not be inspected")


@pytest.mark.parametrize("factory", [dict, UserDict, MappingProxyType, NoTruthMapping])
@pytest.mark.parametrize("empty", [False, True])
def test_mapping_variants_without_truthiness(factory, empty):
    client = replay.FixtureJudgeClient(factory({} if empty else {IDENTITY: GOOD}))
    assert client.calls == []
    if not empty:
        assert client.generate(IDENTITY, "fixture prompt") == GOOD


def test_valid_identity_is_not_trimmed_or_coerced():
    identity = (" C3 ", " 001 ", "hint", "0123456789abcdef" * 4)
    client = replay.FixtureJudgeClient({identity: GOOD})
    assert client.generate(identity, "fixture prompt") == GOOD
    with pytest.raises(KeyError):
        client.generate(("C3", "001", "hint", identity[3]), "fixture prompt")
    assert client.calls[0]["identity"] == identity


def test_snapshot_is_independent_of_source_container_and_exception():
    other = ("C3", "002", "hint", "b" * 64)
    detail = ["original"]
    source = {IDENTITY: GOOD, other: RuntimeError(detail)}
    client = replay.FixtureJudgeClient(source)
    source.clear()
    source[IDENTITY] = replay.FixtureResponse("replacement")
    detail.append("changed")
    assert client.generate(IDENTITY, "fixture prompt") == GOOD
    with pytest.raises(RuntimeError) as caught:
        client.generate(other, "fixture prompt")
    assert caught.value.args == (["original"],)


@pytest.mark.parametrize("value", [None, "response", {}, 3])
def test_response_value_validation_is_preserved(value):
    with pytest.raises(ValueError, match="FixtureResponse or Exception"):
        replay.FixtureJudgeClient({IDENTITY: value})


def test_missing_valid_identity_is_only_item_error_with_fixture_provenance():
    packet = build_tutor_review_packet([
        {"config": "C3", "id": "001", "mode": mode, "question": "2 + 3?",
         "response": "Synthetic fixture", "gold_answer": "5"}
        for mode in ("full", "hint")
    ], rubric_version="week05-v1")
    first, missing = map(replay.replay_identity, packet["items"])
    client = replay.FixtureJudgeClient({first: GOOD})
    result = replay.replay_tutor_judge(packet, client=client)
    assert (result["total"], result["success"], result["error"]) == (2, 1, 1)
    assert [call["identity"] for call in client.calls] == [first, missing]
    assert result["records"][1]["error"] == "client_exception"
    assert result["records"][1]["scores"] is None
    assert result["usage"] is None and result["cost"] is None
    assert result["reviewer_kind"] == "fixture"
    for record in result["records"]:
        assert record["reviewer_kind"] == "fixture"
        assert record["review_status"] == "not_reviewed"
