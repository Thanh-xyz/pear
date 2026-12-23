"""All scores below are synthetic fixtures, never actual Tutor reviews."""
from copy import deepcopy
import json

import pytest

from eval import tutor_judge_replay as replay
from eval.chain_eval import RUBRIC_CRITERIA, build_llm_judge_prompt
from eval.tutor_review_packet import build_tutor_review_packet, compute_packet_agreement
from examples.tutor_judge_replay_offline import run_example


def make_packet(reverse=False):
    samples = [{"config": config, "id": "001", "mode": mode,
                "question": "Tính $2+3$ — tiếng Việt", "response": f"{config}/{mode}",
                "gold_answer": "5"}
               for config in ("C3", "C2") for mode in ("full", "hint")]
    return build_tutor_review_packet(samples[::-1] if reverse else samples,
                                     rubric_version="week05-v1")


def client_for(packet):
    return replay.FixtureJudgeClient({
        replay.replay_identity(item): replay.FixtureResponse(json.dumps(
            dict.fromkeys(RUBRIC_CRITERIA, index + 1)))
        for index, item in enumerate(packet["items"])})


def test_explicit_client_required():
    with pytest.raises(TypeError):
        replay.replay_tutor_judge(make_packet())
    with pytest.raises(TypeError):
        replay.replay_tutor_judge(make_packet(), client=object())


def test_identity_permutation_and_shared_prompt_parser(monkeypatch):
    packet = make_packet()
    original = deepcopy(packet)
    client = client_for(packet)
    parsed = []
    parser = replay.parse_llm_judge_response
    def spy(text):
        parsed.append(text)
        return parser(text)
    monkeypatch.setattr(replay, "parse_llm_judge_response", spy)
    result = replay.replay_tutor_judge(packet, client=client, reference=original)
    assert packet == original
    assert (result["total"], result["success"], result["error"]) == (4, 4, 0)
    assert len(client.calls) == len(parsed) == 4
    for item, call, record in zip(packet["items"], client.calls, result["records"]):
        payload = item["payload"]
        assert call["identity"] == replay.replay_identity(item)
        assert call["prompt"] == build_llm_judge_prompt(
            payload["question"], payload["response"], mode=payload["mode"],
            gold_answer=payload["gold_answer"])
        assert record["payload_hash"] == item["payload_hash"]
        assert record["packet_hash"] == packet["packet_hash"]
        assert record["reviewer_kind"] == "fixture"
        assert record["review_status"] == "not_reviewed"
    permuted = make_packet(reverse=True)
    again = replay.replay_tutor_judge(permuted, client=client)
    def keyed(rows):
        return {(r["config"], r["id"], r["mode"], r["payload_hash"]): r["scores"] for r in rows}
    assert keyed(result["records"]) == keyed(again["records"])
    assert result["packet_hash"] != again["packet_hash"]
    assert result["usage"] is None and result["cost"] is None


@pytest.mark.parametrize("fault", ["payload_hash", "packet_hash", "identity", "duplicate", "order"])
def test_validate_all_before_any_call(fault):
    packet = make_packet()
    client = client_for(packet)
    if fault == "payload_hash":
        packet["items"][-1]["payload_hash"] = "bad"
    elif fault == "packet_hash":
        packet["packet_hash"] = "bad"
    elif fault == "identity":
        packet["items"][-1]["payload"]["id"] = 1
    elif fault == "duplicate":
        packet["items"][-1] = deepcopy(packet["items"][0])
    else:
        packet["items"].reverse()
    with pytest.raises(ValueError):
        replay.replay_tutor_judge(packet, client=client)
    assert client.calls == []


def test_reference_replacement_rejected_before_calls():
    packet, reference = make_packet(), make_packet(reverse=True)
    client = client_for(packet)
    with pytest.raises(ValueError):
        replay.replay_tutor_judge(packet, client=client, reference=reference)
    assert not client.calls


@pytest.mark.parametrize("text", ['{}', '{"correctness": 0}', 'not JSON',
    json.dumps(dict.fromkeys(RUBRIC_CRITERIA, True)),
    json.dumps(dict.fromkeys(RUBRIC_CRITERIA, 6)),
    json.dumps(dict.fromkeys(RUBRIC_CRITERIA, 2.5))])
def test_invalid_rubric_is_not_zero(text):
    packet = make_packet()
    client = replay.FixtureJudgeClient({replay.replay_identity(i): replay.FixtureResponse(text)
                                        for i in packet["items"]})
    result = replay.replay_tutor_judge(packet, client=client)
    assert (result["total"], result["success"], result["error"]) == (4, 0, 4)
    assert all(r["scores"] is None and r["error"] == "invalid_rubric_response"
               for r in result["records"])


def test_exception_error_json_and_missing_schedule(monkeypatch):
    packet = make_packet()
    good = json.dumps(dict.fromkeys(RUBRIC_CRITERIA, 3))
    values = [RuntimeError("do not log this body"), replay.FixtureResponse(good, "failed"),
              replay.FixtureResponse(good)]
    client = replay.FixtureJudgeClient({replay.replay_identity(i): v
                                        for i, v in zip(packet["items"], values)})
    result = replay.replay_tutor_judge(packet, client=client)
    assert (result["total"], result["success"], result["error"]) == (4, 1, 3)
    assert [r["error"] for r in result["records"]] == [
        "client_exception", "response_error", None, "client_exception"]
    assert len(client.calls) == 4
    assert "do not log" not in json.dumps(result)
    assert all(r["scores"] is None for r in result["records"] if r["status"] == "error")


@pytest.mark.parametrize("side", ["human", "judge"])
def test_fixture_cannot_enter_real_agreement(side):
    packet = make_packet()
    rows = replay.replay_tutor_judge(packet, client=client_for(packet))["records"][:2]
    real = deepcopy(rows)
    for row in real:
        row.update(reviewer_kind="judge" if side == "human" else "human", review_status="reviewed")
    # Even manually marking the fixture record reviewed does not bypass kind.
    for row in rows:
        row["review_status"] = "reviewed"
    with pytest.raises(ValueError, match="reviewer_kind"):
        compute_packet_agreement(packet, rows if side == "human" else real,
                                 real if side == "human" else rows, config="C3")


def test_empty_packet_and_example():
    empty = build_tutor_review_packet([], rubric_version="week05-v1")
    result = replay.replay_tutor_judge(empty, client=replay.FixtureJudgeClient({}))
    assert (result["total"], result["success"], result["error"]) == (0, 0, 0)
    assert run_example()["success"] == 2
