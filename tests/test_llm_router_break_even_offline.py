"""AP326: independent cost equation and per-call reconciliation, offline only."""
import socket

import pytest

from examples.llm_router_break_even_offline import run_example, run_scenario
from src.chains import chain
from src.routers import llm_router


@pytest.fixture(autouse=True)
def no_live(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(chain, "_default_client_factory", forbidden)
    monkeypatch.setattr(llm_router, "_default_client_factory", forbidden)


def test_independent_break_even_and_ledger():
    report = run_example()
    assert report["real_prices"] is None
    assert [s["savings_usd"] for s in report["scenarios"]] == [-2, 0, 2]
    for scenario, cheap in zip(report["scenarios"], (2, 4, 6)):
        # Independent hand-specified prices, not the example aggregate/helper.
        n, rating, cheap_price, pro = 8, .25, 1, 2
        q, f = cheap / n, 1 / n
        expected = n * (q * (pro - cheap_price) - rating - f * pro)
        assert scenario["savings_usd"] == expected
        assert scenario["break_even_cheap_fraction"] == (rating + f * pro) / (pro - cheap_price) == .5
        ledger = scenario["ledger"]
        assert len(ledger) == 25  # 8 router + 8 solver + 1 retry + 8 baseline
        assert scenario["unknown_calls"] == 0
        for role in ("router", "solver", "fallback", "baseline"):
            assert scenario[role + "_cost_usd"] == sum(
                c["cost_usd"] for c in ledger if c["role"] == role)
        assert scenario["adaptive_cost_usd"] == sum(
            c["cost_usd"] for c in ledger if c["role"] != "baseline")
        assert sum(r["adaptive_cost_usd"] for r in scenario["rows"]) == scenario["adaptive_cost_usd"]
        assert scenario["baseline_cost_usd"] - scenario["adaptive_cost_usd"] == expected
        for row in scenario["rows"]:
            calls = [c for c in ledger if c["id"] == row["id"]]
            assert row["adaptive_cost_usd"] == sum(c["cost_usd"] for c in calls if c["role"] != "baseline")
            assert row["fallback_cost_usd"] == (2 if row["id"] == "synthetic-00" else 0)
        assert {r["solver_tier"] for r in scenario["rows"]} == {"local", "flash", "pro"}
        for row in scenario["rows"][-2:]:
            assert row["solver_tier"] == "pro"
            assert row["fallback_cost_usd"] == 0
        assert [r["router_failure"] for r in scenario["rows"][-2:]] == ["parse", "client"]


@pytest.mark.parametrize("role", ["router", "solver", "fallback", "baseline"])
@pytest.mark.parametrize("mode", ["usage", "cost"])
def test_unknown_never_becomes_free(role, mode):
    result = run_scenario(4, unknown={("synthetic-00", role): mode})
    assert result["unknown_calls"] == 1
    assert result[role + "_cost_usd"] is None
    assert result["rows"][0][role + "_cost_usd"] is None
    assert result["savings_usd"] is result["savings_fraction"] is None
    if role == "baseline":
        assert result["baseline_cost_usd"] is None
        assert result["adaptive_cost_usd"] == 16
    else:
        assert result["adaptive_cost_usd"] is None
        assert result["rows"][0]["adaptive_cost_usd"] is None
        assert result["baseline_cost_usd"] == 16


@pytest.mark.parametrize("value", [0, 7, True, 2.5])
def test_invalid_sweep(value):
    with pytest.raises(ValueError):
        run_scenario(value)
