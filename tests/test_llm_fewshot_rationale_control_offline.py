from copy import deepcopy
from hashlib import sha256
import socket

import pytest

from examples import llm_fewshot_rationale_control_offline as harness
from src.routers import llm_router


@pytest.fixture(autouse=True)
def forbid_live(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("default factory/network forbidden")
    monkeypatch.setattr(llm_router, "_default_client_factory", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)


def test_conditions_and_rendered_prompt():
    result = harness.run_experiment()
    conditions = result["examples_by_condition"]
    assert conditions["original"] == list(llm_router.FEW_SHOT_EXAMPLES)
    assert [e["difficulty"] for e in conditions["original"]] == [1, 2, 3, 3, 4, 5]
    before = [e["reason"] for e in conditions["original"]]
    assert [e["reason"] for e in conditions["swapped"]] == before[1:] + before[:1]
    assert all(e["reason"].strip() for e in conditions["meaningless"])
    changed = [r for r in result["field_controls"] if r["changed"]]
    assert len(changed) == 12
    assert {r["field"] for r in changed} == {"reason"}
    assert len(result["field_controls"]) == 72
    assert len(result["prompts"]) == 6
    for call in result["prompts"]:
        prompt = call["prompt"]
        assert call["prompt_sha256"] == sha256(prompt.encode()).hexdigest()
        assert prompt == llm_router.build_difficulty_prompt(
            harness.QUERIES[call["query_index"]], examples=conditions[call["condition"]])
    for index in range(2):
        assert len({r["prompt_sha256"] for r in result["prompts"]
                    if r["query_index"] == index}) == 3


@pytest.mark.parametrize("mutation", ["difficulty", "question", "order", "count", "blank"])
def test_reject_confounding(mutation):
    baseline = harness.make_conditions()["original"]
    candidate = deepcopy(baseline)
    if mutation == "difficulty":
        candidate[0]["difficulty"] = 2
    elif mutation == "question":
        candidate[0]["question"] += " changed"
    elif mutation == "order":
        candidate[0], candidate[1] = candidate[1], candidate[0]
    elif mutation == "count":
        candidate.pop()
    else:
        candidate[0]["reason"] = " "
    with pytest.raises(ValueError):
        harness.validate_control(baseline, candidate)


def test_fixtures_separate_and_deterministic():
    first = harness.run_experiment()
    assert first == harness.run_experiment()
    rows = first["response_fixtures"]
    for name in harness.CONDITIONS:
        pair = [r for r in rows if r["condition"] == name]
        assert pair[0]["difficulty"] == 3
        assert pair[1]["difficulty"] is None
        assert pair[1]["parse_error"] is True
        assert all(r["cost_usd"] is None and r["latency_s"] is None for r in pair)
    assert first["review_status"] == "not_reviewed"
    assert first["synthetic"] is True


def test_client_rejects_unregistered_prompt():
    client = harness.FixtureClient(harness.make_conditions()["original"])
    with pytest.raises(ValueError):
        client.generate("unexpected")
    assert client.calls == []
