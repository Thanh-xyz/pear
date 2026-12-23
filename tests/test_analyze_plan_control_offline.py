"""Content control and independent accounting; network is forbidden."""
from copy import deepcopy
import inspect
import itertools

import pytest

from examples import analyze_plan_control_offline as ex
from src.chains.chain import run_chain


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network/default client forbidden")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def test_full_paired_control():
    payload = ex.run_example()
    assert len(payload["rows"]) == 24 and len(payload["paired_rows"]) == 8
    assert sum(r["calls"] for r in payload["rows"]) == 120
    for row in payload["rows"]:
        assert row["verify_outcomes"] == [False, True]
        assert row["verify_passed"] is True
        assert row["correct"] is (row["condition"] == "useful")
        assert (row["input_tokens"], row["output_tokens"]) == (55, 35)
        assert all(row[k] is None for k in ("thinking_tokens", "cost_usd", "latency_s"))
    for row in payload["paired_rows"]:
        for c in ex.CONDITIONS:
            assert row[f"{c}_calls"] == 5
            assert row[f"{c}_verify_outcomes"] == [False, True]
            assert row[f"{c}_correct"] is (c == "useful")


@pytest.mark.parametrize("config", ex.CONFIGS)
def test_plan_changes_solve_input_not_question(config, monkeypatch):
    assert tuple(inspect.signature(ex.PlanFactory).parameters) == ("analysis",)
    # Poison the scoring table: transport/execution must not consult it.
    monkeypatch.setattr(ex, "GOLD", None)
    prompts, answers = [], []
    for condition in ex.CONDITIONS:
        analysis = ex.analysis_for(ex.PLANS[condition])
        factory = ex.PlanFactory(analysis)
        assert set(vars(factory)) == {"analysis", "ledger"}
        result = run_chain("Tính 9 + 12.", config=config, max_verify_retries=1,
                           client_factory=factory)
        ex.reconcile("Tính 9 + 12.", config, analysis, factory.ledger, result)
        prompt = factory.ledger[1]["prompt"]
        assert "Đề bài:\nTính 9 + 12.\n" in prompt
        assert ex.read_analysis(prompt) == analysis
        prompts.append(prompt)
        answers.append(result.final_text)
    assert len(set(prompts)) == 3
    assert answers == ["Đáp án: 21", "Đáp án: 9", "Đáp án: -3"]


@pytest.mark.parametrize("order", list(itertools.permutations(ex.CONDITIONS)))
def test_condition_order_independent(order):
    baseline = ex.run_example()
    reordered = ex.run_example(order)
    key = lambda r: (r["id"], r["config"], r["condition"])
    for field in ("rows", "runs"):
        assert sorted(baseline[field], key=key) == sorted(reordered[field], key=key)
    assert baseline["paired_rows"] == reordered["paired_rows"]
    assert baseline["fixture_sha256"] == reordered["fixture_sha256"]


@pytest.mark.parametrize("damage", ["tier", "attempt", "plan", "feedback", "response", "total"])
def test_reconciliation_rejects_corruption(damage):
    question = "Tính 2 + 3."
    analysis = ex.analysis_for(ex.PLANS["useful"])
    factory = ex.PlanFactory(analysis)
    result = run_chain(question, config="C2-mix", max_verify_retries=1, client_factory=factory)
    ledger = deepcopy(factory.ledger)
    if damage in ("tier", "attempt"):
        ledger[1][damage] = "corrupt"
    elif damage == "plan":
        ledger[1]["prompt"] = ledger[1]["prompt"].replace("Cộng hai số", "Đọc hai số")
    elif damage == "feedback":
        ledger[3]["prompt"] = ledger[3]["prompt"].replace(ex.VERIFY_SCHEDULE[0]["loi"], "missing")
    elif damage == "response":
        ledger[2]["response"]["output_tokens"] = 999
    else:
        result.input_tokens = 999
    with pytest.raises(AssertionError):
        ex.reconcile(question, "C2-mix", analysis, ledger, result)
