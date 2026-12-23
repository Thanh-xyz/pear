"""AP179 offline paired positive/negative feedback controls."""
from copy import deepcopy

import pytest

from examples.verify_feedback_ablation_offline import (
    ARMS, CONFIGS, GOLD, RuleFactory, fixed_fixture, fixture_hash, run_example,
)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP179 forbids sockets and default clients")
    monkeypatch.setattr("socket.socket", forbidden)
    monkeypatch.setattr("socket.create_connection", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)


@pytest.mark.parametrize("config", CONFIGS)
def test_detection_delivery_and_correction_are_distinct(config):
    payload = run_example()
    rows = {(r["id"], r["arm"]): r for r in payload["rows"] if r["config"] == config}
    for arm in ARMS:
        repaired = rows["repair", arm]
        stuck = rows["stubborn", arm]
        unknown = rows["unknown", arm]
        assert repaired["error_detected"] and repaired["feedback_delivered"]
        assert repaired["correct"] == repaired["answer_changed"] == (arm == "responsive")
        assert repaired["verify_passed"] == (arm == "responsive")
        assert stuck["error_detected"] and stuck["feedback_delivered"]
        assert not stuck["correct"] and not stuck["answer_changed"]
        assert stuck["verify_passed"] is False
        assert unknown["verify_passed"] is None and unknown["calls"] == 3
        assert not unknown["error_detected"] and not unknown["feedback_delivered"]
        assert repaired["calls"] == stuck["calls"] == 5


def test_paired_scope_prompts_and_telemetry():
    payload = run_example()
    assert len(payload["rows"]) == 12
    assert sum(r["calls"] for r in payload["rows"]) == 52
    for case in fixed_fixture()["cases"]:
        for arm in ARMS:
            pair = [r for r in payload["runs"] if r["id"] == case["id"] and r["arm"] == arm]
            assert len(pair) == 2
            assert [c["prompt"] for c in pair[0]["ledger"]] == [c["prompt"] for c in pair[1]["ledger"]]
            for run in pair:
                result = run["result"]
                n = result["total_calls"]
                assert (result["input_tokens"], result["output_tokens"],
                        result["thinking_tokens"], result["latency_s"]) == (11*n, 7*n, 2*n, .25*n)
                assert result["cost_usd"] is None
        # Initial prompt and error feedback are identical across treatment/control.
        for config in CONFIGS:
            pair = [r for r in payload["runs"] if r["id"] == case["id"] and r["config"] == config]
            assert [c["prompt"] for c in pair[0]["ledger"][:4]] == [c["prompt"] for c in pair[1]["ledger"][:4]]


def test_rules_require_feedback_not_just_second_call():
    case = fixed_fixture()["cases"][0]
    prompt = case["question"] + "\nPhân tích & kế hoạch:\n"
    client = RuleFactory(case, "responsive")("pro")
    assert client.generate(prompt)["text"] == "Đáp án: 5"
    assert client.generate(prompt)["text"] == "Đáp án: 5"
    assert client.generate(prompt + case["feedback"])["text"] == "Đáp án: 6"
    negative = RuleFactory(case, "ignore_feedback")("pro")
    assert negative.generate(prompt + case["feedback"])["text"] == "Đáp án: 5"


def test_fixture_not_mutated_and_replay_is_deterministic():
    fixture = fixed_fixture()
    before = deepcopy(fixture)
    a = run_example(fixture)
    assert fixture == before
    assert a == run_example(fixture)
    assert a["fixture_sha256"] == fixture_hash(before)


def test_correctness_is_independent_of_verify(monkeypatch):
    # Scorer intervention changes correctness only, never fake output/verdict/trace.
    before = run_example()
    monkeypatch.setitem(GOLD, "repair", "999")
    after = run_example()
    assert before["runs"] == after["runs"]
    assert sum(r["correct"] for r in before["rows"]) == 2
    assert not any(r["correct"] for r in after["rows"])
