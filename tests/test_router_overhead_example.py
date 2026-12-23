"""Offline wiring, not an accounting implementation or provider benchmark."""
import socket

import pytest

from examples.router_overhead_offline import FakeFactory, QUESTION, run_example
from src.chains import chain
from src.routers import llm_router


@pytest.fixture(autouse=True)
def forbid_live(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/default factory forbidden in offline example")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(chain, "_default_client_factory", forbidden)
    monkeypatch.setattr(llm_router, "_default_client_factory", forbidden)


def test_same_question_two_router_tiers_reconcile_without_history():
    result = run_example()
    assert len(result["rows"]) == 10
    assert result["real_prices"] is result["real_provider_latency"] is None
    for tier, unit in (("local", 0.001), ("flash", 0.003)):
        rows = [r for r in result["rows"] if r["router_tier"] == tier]
        assert [r["router_calls"] for r in rows] == [1, 1, 1, 1, 0]
        assert [r["solver_calls"] for r in rows] == [1] * 5
        assert [r["solver_tier"] for r in rows] == ["flash"] * 3 + ["pro", "flash"]
        for index, row in enumerate(rows):
            assert row["question"] == QUESTION and row["difficulty_fixture"] == 3
            assert row["solver_call_tiers"] == [row["solver_tier"]]
            assert row["solver_cost"] == 0.02
            assert row["total_cost"] == row["pipeline_cost"] == row["store_cost"]
            assert row["x_router"]["cost_usd"] == row["router_cost"]
            assert row["x_router"]["tier"] == tier
            if index == 2:
                assert row["router_cost"] is row["total_cost"] is None
                assert row["tokens_in"] is row["tokens_out"] is row["thinking_tokens"] is None
            else:
                expected_router = 0 if index == 4 else (index + 1) * unit
                assert row["router_cost"] == pytest.approx(expected_router)
                assert row["total_cost"] == pytest.approx(expected_router + 0.02)
                assert row["tokens_in"] == (23 if index == 4 else 34)
                assert row["tokens_out"] == (5 if index == 4 else 8)
                assert row["thinking_tokens"] == (7 if index == 4 else 9)
            logged = row["synthetic_logged_latency"]
            assert logged["router"] == ([] if index == 4 else [9.0])
            assert logged["solver"] == [17.0]
            measured = row["measured_in_process_wall_clock_ms"]
            assert 0 <= measured["router"] <= measured["request"]
        assert rows[-1]["x_router"]["bypassed"]
        assert rows[-1]["measured_in_process_wall_clock_ms"]["router"] == 0
        stats = result["store_stats"][tier]
        assert stats["total_requests"] == 5
        assert stats["unknown_cost_requests"] == 1
        assert stats["total_cost_usd"] is None
        assert stats["known_cost_usd"] == pytest.approx(0.08 + 7 * unit)
        assert stats["cache_hits"] == 0


def test_factory_ledger_counts_generate_not_client_construction():
    factory = FakeFactory("router")
    client = factory("local")
    assert factory.calls == []
    client.generate(QUESTION)
    client.generate(QUESTION)
    assert len(factory.calls) == 2
    assert all(c["tier"] == "local" and c["prompt"] == QUESTION for c in factory.calls)
    assert [c["response"]["cost_usd"] for c in factory.calls] == [0.001, 0.002]
