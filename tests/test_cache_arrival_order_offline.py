"""Integration checks of arrival order, identity, correctness and actual calls."""
from collections import Counter
import socket

import pytest

from examples import cache_arrival_order_offline as demo
from proxy.pipeline import ProxyPipeline
from src.cache import SemanticCache


def indexed(run):
    return {r["id"]: {k: v for k, v in r.items() if k != "position"}
            for r in run["records"]}


def test_real_components_and_same_request_multiset():
    assert issubclass(demo.ObservedCache, SemanticCache)
    assert demo.ProxyPipeline is ProxyPipeline
    ids = Counter(r["id"] for r in demo.REQUESTS)
    assert len(demo.ORDERS) >= 3
    assert all(Counter(order) == ids for order in demo.ORDERS.values())
    assert demo.REQUESTS[0]["question"] == demo.REQUESTS[1]["question"]
    assert demo.THRESHOLD == 0.90


def test_disabled_cache_is_id_invariant():
    report = demo.run_example()
    runs = [r for r in report["runs"] if not r["cache_enabled"]]
    assert all(indexed(r) == indexed(runs[0]) for r in runs)
    for run in runs:
        assert run["summary"]["solver_calls"] == 4
        assert run["summary"]["correct_answers"] == 4
        assert run["summary"]["cache_lookups"] == 0
        assert run["summary"]["final_cache_size"] == 0


def test_warmup_changes_source_hit_rate_and_correctness():
    runs = {r["order"]: r for r in demo.run_example()["runs"] if r["cache_enabled"]}
    assert [runs[n]["summary"]["hits"] for n in demo.ORDERS] == [2, 3, 2]
    assert [runs[n]["summary"]["solver_calls"] for n in demo.ORDERS] == [2, 1, 2]
    assert [runs[n]["summary"]["hit_rate"] for n in demo.ORDERS] == [0.5, 0.75, 0.5]
    assert [runs[n]["summary"]["correct_answers"] for n in demo.ORDERS] == [4, 3, 3]
    assert indexed(runs["sum_first"])["paraphrase"]["source_entry_id"] == "sum"
    wrong = indexed(runs["product_first"])["paraphrase"]
    assert wrong["source_entry_id"] == "product"
    assert wrong["cached"] and wrong["match_type"] == "semantic"
    assert wrong["entry_correct"] is False and wrong["answer_correct"] is False
    assert wrong["answer"] == "6" and wrong["gold"] == "5"
    exact = indexed(runs["sum_first"])["repeat"]
    assert exact["match_type"] == "exact" and exact["source_entry_id"] == "sum"


def test_ledgers_join_and_repeated_run_isolation():
    report = demo.run_example()
    assert report == demo.run_example()
    assert len(report["joined_by_id"]) == 24
    for run in report["runs"]:
        summary = run["summary"]
        assert summary["requests"] == summary["hits"] + summary["misses"] == 4
        assert summary["misses"] == summary["solver_calls"] == len(run["call_ledger"])
        for row in run["records"]:
            calls = [c for c in run["call_ledger"] if c["request_id"] == row["id"]]
            assert len(calls) == row["solver_calls"] == int(not row["cached"])
            if calls:
                assert calls[0]["answer"] == row["answer"]
        assert summary["correct_entry_hits"] + summary["wrong_entry_hits"] == summary["hits"]
    assert report["provider_price_usd"] is None
    assert report["model_latency_ms"] is None
    assert report["token_usage"] is None


def test_offline_guard_fails_closed():
    with demo.offline_only():
        with pytest.raises(AssertionError, match="forbids"):
            socket.create_connection(("example.invalid", 443))
        from src.chains import chain
        with pytest.raises(AssertionError, match="forbids"):
            chain._default_client_factory("flash")
