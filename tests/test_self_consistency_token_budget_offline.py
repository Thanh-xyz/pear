"""Behavioral witnesses for call-matched vs token-matched replay."""
import hashlib
import importlib
import json
import socket
import sys

import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("offline harness attempted network")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setitem(sys.modules, "src.llm_client", None)


def test_call_and_token_matched_witness():
    from examples.self_consistency_token_budget_offline import run_example
    result = run_example()
    cells = {(s["schedule"], s["mode"]): s for s in result["summaries"]}
    short, long = (cells[(s, "fixed_k")] for s in ("short", "long"))
    assert short["calls"] == long["calls"] == 9
    assert (short["output_tokens"], long["output_tokens"]) == (90, 270)
    assert short["covered"] == long["covered"] == 3
    assert short["synthetic_correct"] == long["synthetic_correct"] == 2
    assert short["assumed_output_cost_usd"] == pytest.approx(.00018)
    assert long["assumed_output_cost_usd"] == pytest.approx(.00054)
    short, long = (cells[(s, "token_threshold")] for s in ("short", "long"))
    assert short["output_tokens"] == long["output_tokens"] == 90
    assert (short["calls"], long["calls"]) == (9, 3)
    assert (short["coverage"], long["coverage"]) == (1, 0)
    assert long["synthetic_accuracy_covered"] is None
    assert all(r["synthetic_correct"] is None for r in result["rows"]
               if r["schedule"] == "long" and r["mode"] == "token_threshold")
    for row in result["rows"]:
        assert row["output_tokens"] == sum(e["output_tokens"] for e in row["ledger"])
        assert row["calls"] == len(row["ledger"])
        running = 0
        for entry in row["ledger"]:
            assert entry["observed_tokens_before_dispatch"] == running
            running += entry["output_tokens"]
            assert entry["cumulative_output_tokens"] == running


def test_no_lookahead_and_whole_overflow_call_is_charged():
    from examples.self_consistency_token_budget_offline import replay
    def tape():
        yield {"response": "42", "output_tokens": 8}
        yield {"response": "42", "output_tokens": 27}
        pytest.fail("unobserved suffix read after budget stop")
    row = replay(tape(), token_budget=30, price=2)
    assert row["calls"] == 2  # must dispatch at prefix 8, cannot peek at 27
    assert row["output_tokens"] == 35
    assert row["overshoot_tokens"] == 5
    assert row["answer"] == "42"  # completed overflow response contributes vote
    assert row["assumed_output_cost_usd"] == pytest.approx(.00007)
    assert row["stop_reason"] == "token_threshold"


def test_unknown_usage_stops_budget_but_is_not_zero():
    from examples.self_consistency_token_budget_offline import replay
    tape = [{"response": "42", "output_tokens": 10},
            {"response": "42", "output_tokens": None},
            {"response": "0", "output_tokens": 900}]
    row = replay(tape, token_budget=30, price=2)
    assert row["calls"] == 2
    assert row["known_output_tokens"] == 10
    assert row["unknown_token_calls"] == 1
    assert row["output_tokens"] is row["assumed_output_cost_usd"] is None
    assert row["stop_reason"] == "unknown_usage"
    assert row["answer"] == "42"
    assert replay(tape)["calls"] == 3
    assert replay(tape)["assumed_output_cost_usd"] is None


def test_repeatable_hash_and_import_safe(capsys):
    module = importlib.import_module("examples.self_consistency_token_budget_offline")
    importlib.reload(module)
    assert capsys.readouterr().out == ""
    result = module.run_example()
    assert result == module.run_example()
    encoded = json.dumps(module.fixed_fixture(), sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert result["input_sha256"] == hashlib.sha256(encoded.encode()).hexdigest()
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("usage", [-1, True, 1.5, float("nan")])
def test_invalid_token_metadata_rejected(usage):
    from examples.self_consistency_token_budget_offline import replay
    with pytest.raises(ValueError, match="output_tokens"):
        replay([{"response": "42", "output_tokens": usage}])


def test_gold_is_scoring_only(monkeypatch):
    from examples import self_consistency_token_budget_offline as module
    before = module.run_example()
    fixture = module.fixed_fixture()
    fixture["correctness_table"] = {qid: "999" for qid in fixture["questions"]}
    monkeypatch.setattr(module, "fixed_fixture", lambda: fixture)
    after = module.run_example()
    for left, right in zip(before["rows"], after["rows"]):
        assert left["ledger"] == right["ledger"]
        assert left["answer"] == right["answer"]
    assert sum(s["synthetic_correct"] for s in after["summaries"]) == 0
