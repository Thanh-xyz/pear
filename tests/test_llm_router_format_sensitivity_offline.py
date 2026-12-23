"""Network-denied mechanism tests, not claims about model robustness."""
from copy import deepcopy
import socket

import pytest

from examples import llm_router_format_sensitivity_offline as harness
import src.routers.llm_router as router_module


@pytest.fixture(autouse=True)
def deny_live(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default client forbidden")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(router_module, "_default_client_factory", forbidden)


def test_real_router_paired_matrix_and_calls(monkeypatch):
    original = router_module.LLMRouter.route_with_telemetry
    invocations = []

    def spy(self, questions, threshold):
        invocations.append((tuple(questions), threshold))
        return original(self, questions, threshold)
    monkeypatch.setattr(router_module.LLMRouter, "route_with_telemetry", spy)
    result = harness.run_example()
    assert result["metadata"]["generation_calls"] == 6 * 5
    assert len(invocations) == 5 and len(set(invocations)) == 1
    records = result["observations"]
    assert records[records.condition == "standard"].tier.tolist() == [0, 0, 1, 2, 2, 0]
    for condition in harness.CONDITIONS[1:]:
        group = result["transitions"].query("condition == @condition")
        assert group.pivot(index="standard_tier", columns="variant_tier", values="count").values.tolist() == [
            [0, 0, 3], [0, 0, 1], [0, 0, 2]]
        row = result["comparisons"].query("condition == @condition").iloc[0]
        assert row.fallback == 6
        assert row.parse_error == (0 if condition == "client_error" else 6)
        assert row.client_error == (6 if condition == "client_error" else 0)
        assert (row.observed_correctness_pairs, row.unobserved_correctness_pairs) == (5, 1)
        assert (row.improved, row.degraded, row.unchanged) == (1, 2, 2)


def test_missing_telemetry_remains_null_and_known_is_not_total():
    result = harness.run_example()
    for row in result["observations"].to_dict("records"):
        if row["id"] != "format-001":
            assert all(row[field] is None for field in harness.MEASUREMENTS)
    for row in result["overhead"].to_dict("records"):
        assert row["known_count"] == 1 and row["unknown_count"] == 5
        assert row["strict_total"] is None
    for summary in result["metadata"]["router_summaries"]:
        assert summary["total_router_cost_usd"] is None
        assert summary["known_router_cost_usd"] == 0.001
        assert summary["unknown_cost_calls"] == 5


def test_input_immutability_and_correctness_independent():
    fixture, outcomes = deepcopy(harness.FIXTURE), deepcopy(harness.CORRECTNESS)
    before = deepcopy((fixture, outcomes))
    baseline = harness.run_example(fixture, outcomes)
    assert (fixture, outcomes) == before
    changed = {row.id: (None, None, None) for row in fixture}
    unobserved = harness.run_example(fixture, changed)
    assert unobserved["comparisons"].observed_correctness_pairs.tolist() == [0] * 4
    assert unobserved["observations"].correctness.tolist() == [None] * 30
    assert baseline["observations"].drop(columns="correctness").equals(
        unobserved["observations"].drop(columns="correctness"))
    assert baseline["transitions"].equals(unobserved["transitions"])


def test_client_error_text_is_valid_but_not_a_rating():
    factory = harness.FakeFactory(harness.FIXTURE, "client_error")
    router = router_module.LLMRouter(client_factory=factory)
    tiers, observations = router.route_with_telemetry([c.question for c in harness.FIXTURE], 0.5)
    assert tiers == [2] * 6
    for response, observation in zip(factory.responses, observations, strict=True):
        assert router_module.parse_difficulty_json(response["text"])[0] is not None
        assert observation["difficulty"] is None
        assert observation["error"] == "client_error" and not observation["parse_error"]


def test_duplicate_ids_rejected_before_routing():
    with pytest.raises(ValueError, match="Unique"):
        harness.run_example((harness.FIXTURE[0], harness.FIXTURE[0]))
