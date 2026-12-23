"""Paired offline execution must never instantiate clients or touch the network."""
import importlib
import json
import socket
import sys
import types

import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network/default client forbidden")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    poison = types.ModuleType("src.llm_client")
    poison.__getattr__ = forbidden
    monkeypatch.setitem(sys.modules, "src.llm_client", poison)


def test_import_safe_and_runtime_dispatch(monkeypatch, capsys):
    import src.routers.hybrid_cascade as runtime
    original = runtime.run_hybrid_cascade
    seen = []
    def tracked(*args, **kwargs):
        seen.append(args[1])
        return original(*args, **kwargs)
    monkeypatch.setattr(runtime, "run_hybrid_cascade", tracked)
    module = importlib.import_module("examples.hybrid_cascade_comparison_offline")
    module = importlib.reload(module)
    assert not seen and capsys.readouterr().out == ""
    payload = module.run_example()
    assert len(seen) == 5
    assert payload == module.run_example()
    json.dumps(payload, allow_nan=False)


def test_paired_schedules_branches_tradeoff_and_unknown():
    from examples.hybrid_cascade_comparison_offline import run_example, comparison_tables, content_hash
    payload = run_example()
    assert payload["synthetic_only"] and payload["fixture"]["synthetic_only"]
    assert payload["input_sha256"] == content_hash(payload["fixture"])
    pairs = {p["id"]: p for p in payload["paired"]}
    assert len(pairs) == 5 and len(payload["rows"]) == 10
    assert pairs["local_0"]["hybrid_calls_local"] == 2
    assert pairs["flash_1"]["hybrid_calls_flash"] == 2
    for ident in ("local_0", "flash_1", "unknown_0"):
        assert pairs[ident]["hybrid_branch"] == "cascade"
        assert pairs[ident]["calls_avoided"] == 0
    for ident in ("hard_direct_2", "easy_direct_2"):
        pair = pairs[ident]
        assert pair["hybrid_branch"] == "direct_pro"
        assert pair["hybrid_final_tier"] == "pro"
        assert [pair[f"hybrid_calls_{tier}"] for tier in ("local", "flash", "pro")] == [0, 0, 1]
    assert pairs["hard_direct_2"]["calls_avoided"] == 4
    assert pairs["hard_direct_2"]["hybrid_minus_cascade_total_cost_usd"] < 0
    assert pairs["easy_direct_2"]["calls_avoided"] == 1
    assert pairs["easy_direct_2"]["hybrid_minus_cascade_total_cost_usd"] > 0
    assert pairs["easy_direct_2"]["hybrid_minus_cascade_accounted_latency_s"] > 0
    assert pairs["unknown_0"]["hybrid_total_cost_usd"] is None
    assert pairs["unknown_0"]["hybrid_accounted_latency_s"] is None
    assert pairs["unknown_0"]["hybrid_minus_cascade_total_cost_usd"] is None
    assert payload["calls_avoided"] == 5
    summaries = {s["policy"]: s for s in payload["policy_summaries"]}
    assert summaries["cascade"]["calls_count"] == 15
    assert summaries["hybrid"]["calls_count"] == 10
    assert summaries["hybrid"]["router_cost_usd"] == pytest.approx(.0025)
    assert summaries["hybrid"]["router_latency_s"] == .625
    assert summaries["hybrid"]["total_cost_usd"] is None
    paired, _ = comparison_tables(payload)
    assert paired.loc[4, "hybrid_total_cost_usd"] is None
    for scenario in payload["fixture"]["scenarios"]:
        assert scenario["sha256"] == content_hash({k: v for k, v in scenario.items() if k != "sha256"})
    for ledger in payload["dispatch_ledgers"]:
        scenario = next(s for s in payload["fixture"]["scenarios"] if s["id"] == ledger["id"])
        for call in ledger["calls"]:
            expected = scenario["streams"][call["tier"]][call["position"]]
            assert call["response"] == expected["response"] and call["meta"] == expected["meta"]


def test_reconciliation_detects_tampered_trace():
    from examples.hybrid_cascade_comparison_offline import run_example, reconcile
    ledger = run_example()["dispatch_ledgers"][0]
    ledger["result"]["trace"][0]["cost_usd"] = 999
    with pytest.raises(AssertionError):
        reconcile(ledger["result"], ledger["calls"], hybrid=False)
