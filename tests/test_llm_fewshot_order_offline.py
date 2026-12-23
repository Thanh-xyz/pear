"""Prompt-dependent fake clients must exercise the real router, offline only."""
from copy import deepcopy
import json

import pytest

from examples.llm_fewshot_order_offline import (
    EXAMPLES, ORDERS, QUERIES, PromptClient, run_experiment,
)
from src.routers.llm_router import build_difficulty_prompt


@pytest.fixture(scope="module")
def result():
    return run_experiment()


def test_locked_examples_and_no_mutation(result):
    examples = deepcopy(EXAMPLES)
    before = deepcopy(examples)
    assert run_experiment(examples=examples) == result
    assert examples == before == EXAMPLES
    assert sorted(e["difficulty"] for e in examples) == [1, 2, 3, 3, 4, 5]
    assert len(ORDERS) == 3
    assert all(sorted(order) == list(range(6)) for order in ORDERS.values())
    assert result["threshold"] == 0.5
    assert all(set(ids) == {e["id"] for e in EXAMPLES}
               for ids in result["example_ids_by_order"].values())


def test_control_invariant_sensitive_moves(result):
    control = [r for r in result["paired"] if r["mode"] == "control"]
    sensitive = [r for r in result["paired"] if r["mode"] == "sensitive"]
    assert len(control) == len(sensitive) == 8
    assert not any(r["changed"] for r in control)
    assert sum(r["changed"] for r in sensitive) == 4
    transitions = {(r["baseline_tier"], r["tier"]) for r in sensitive if r["changed"]}
    assert transitions == {(0, 2), (0, 1)}


def test_query_order_is_independent(result):
    assert run_experiment(reverse_queries=True) == result


def test_ledger_reconciles_and_unknowns_stay_null(result):
    assert len(result["observations"]) == len(result["ledger"]) == 24
    for summary in result["summaries"]:
        assert summary["ledger_calls"] == len(QUERIES)
    assert sum(r["fallback"] for r in result["observations"]) == 12
    for observation, call in zip(result["observations"], result["ledger"], strict=True):
        assert all(observation[k] == call[k] for k in ("mode", "order", "id"))
        for key in ("cost_usd", "input_tokens", "output_tokens", "thinking_tokens"):
            assert observation[key] is None
        if observation["fallback"]:
            assert observation["tier"] == 2
            assert observation["difficulty"] is None
        assert observation["latency_s"] == 0.001
    assert all(s["total_router_cost_usd"] is None for s in result["summaries"])
    json.dumps(result, allow_nan=False)


def test_fake_uses_rendered_content_not_expected_results():
    question = "Unseen synthetic query with no registered ID."
    for mode in ("control", "sensitive"):
        client = PromptClient(mode)
        for rating in (1, 3, 5):
            modified = [{**e, "difficulty": rating} for e in EXAMPLES]
            response = client.generate(build_difficulty_prompt(question, examples=modified))
            assert json.loads(response["text"])["difficulty"] == rating
        assert len(client.ledger) == 3


def test_error_types_remain_distinct(result):
    for row in result["observations"]:
        if row["id"] == "q-parse":
            assert row["parse_error"] and row["error"] is None
        if row["id"] == "q-client":
            assert not row["parse_error"] and row["error"] == "client_error"
