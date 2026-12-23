"""Hand-calculated budgets for the actual cascade, guarded against live calls."""
import hashlib
import importlib
import json
import socket
import sys

import pytest


@pytest.fixture(autouse=True)
def forbid_live(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("offline example attempted network/default client")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    # Reject importing the default client at all, including any key loading.
    monkeypatch.setitem(sys.modules, "src.llm_client", None)


def test_import_safe_and_repeatable(capsys):
    module = importlib.import_module("examples.self_consistency_budget_offline")
    importlib.reload(module)
    assert capsys.readouterr().out == ""
    first = module.run_example()
    assert first == module.run_example()
    encoded = json.dumps(module.fixed_fixture(), sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert first["input_sha256"] == hashlib.sha256(encoded.encode()).hexdigest()
    assert first["data_kind"] == "synthetic"
    assert len(first["rows"]) == 15
    json.dumps(first, allow_nan=False)


@pytest.mark.parametrize("k,v,tiers,counts,known_cost,known_latency", [
    (2, 2, ["local", "flash", "pro", "flash", "local"], (10, 6, 2), .260, 28),
    (3, 2, ["local", "flash", "pro", "flash", "local"], (15, 9, 3), .395, 43),
    (3, 3, ["local", "flash", "pro", "flash", "flash"], (15, 12, 3), .425, 49),
])
def test_hand_calculated_matrix(k, v, tiers, counts, known_cost, known_latency):
    from examples.self_consistency_budget_offline import run_example
    output = run_example()
    rows = [r for r in output["rows"] if (r["k"], r["min_votes"]) == (k, v)]
    assert [r["final_tier"] for r in rows] == tiers
    for row, final_tier in zip(rows, tiers):
        depth = ("local", "flash", "pro").index(final_tier) + 1
        assert row["calls_by_tier"] == dict(zip(("local", "flash", "pro"),
                                               [k if i < depth else 0 for i in range(3)]))
        assert row["calls_count"] == k * depth
        cost = k * [.001, .011, .111][depth - 1]
        latency = k * [1, 3, 7][depth - 1]
        missing = row["scenario_id"] == "empty_votes_partial_metadata"
        assert row["known_cost_usd"] == pytest.approx(cost - (.01 if missing else 0))
        assert row["known_latency_s"] == latency - (2 if missing else 0)
        assert row["unknown_cost_count"] == row["unknown_latency_count"] == int(missing)
        if missing:
            assert row["cost_usd"] is row["latency_s"] is None
        else:
            assert row["cost_usd"] == pytest.approx(cost)
            assert row["latency_s"] == latency
        assert row["acceptance_reason"] == (
            "pro_fallback" if row["scenario_id"] == "pro_fallback" else "consensus")
    summary = next(s for s in output["config_summaries"] if (s["k"], s["min_votes"]) == (k, v))
    assert tuple(summary["calls_by_tier"].values()) == counts
    assert summary["calls_count"] == sum(counts)
    assert summary["cost_usd"] is summary["latency_s"] is None
    assert summary["known_cost_usd"] == pytest.approx(known_cost)
    assert summary["known_latency_s"] == known_latency
    assert summary["unknown_cost_count"] == summary["unknown_latency_count"] == 1
