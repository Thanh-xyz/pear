"""Offline paired runtime regression tests (no transport or credentials)."""
from copy import deepcopy
import json
import socket

import pytest

from examples import cascade_local_contribution_offline as demo


@pytest.fixture
def payload(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    return demo.run_example()


def test_same_ids_and_real_runtime(payload, monkeypatch):
    original = demo.cascade.run_self_consistency_cascade
    seen = []
    def spy(*args, **kwargs):
        seen.append(tuple(demo.cascade.TIERS))
        return original(*args, **kwargs)
    monkeypatch.setattr(demo.cascade, "run_self_consistency_cascade", spy)
    assert demo.run_example() == payload
    assert seen == [demo.TIERS, ("flash", "pro")] * 5
    assert demo.cascade.TIERS == demo.TIERS
    assert len(payload["paired"]) == 5 and len(payload["rows"]) == 10


def test_no_local_two_tier_and_identical_cloud_schedule(payload):
    observed = {}
    for run in payload["runs"]:
        for call in run["ledger"]:
            if run["config"] == "two_tier":
                assert call["tier"] != "local"
            address = (call["id"], call["tier"], call["vote"])
            assert observed.setdefault(address, call) == call
    # Including a tier skipped in one arm cannot shift Flash's first vote.
    fixture = payload["fixture"]["scenarios"][0]
    fake = demo.LockedSchedule(fixture, ("flash", "pro"))
    assert fake(tier="flash", prompt=fixture["question"], temperature=.7)[0] == "4"
    assert fake.ledger[0]["vote"] == 0


def test_synthetic_correctness_independent_from_consensus(payload):
    rows = {(r["id"], r["config"]): r for r in payload["rows"]}
    assert rows["local_correct", "three_tier"]["correct"] is True
    wrong = rows["local_wrong", "three_tier"]
    assert wrong["final_tier"] == "local" and wrong["correct"] is False
    assert rows["local_wrong", "two_tier"]["correct"] is True
    assert rows["local_disagrees_flash", "three_tier"]["final_tier"] == "flash"
    assert rows["local_disagrees_pro", "three_tier"]["final_tier"] == "pro"


def test_trace_and_paired_deltas(payload):
    totals = {}
    for run in payload["runs"]:
        assert demo.totals(run["trace"]) == demo.totals(run["ledger"])
        totals[run["id"], run["config"]] = demo.totals(run["trace"])
    for pair in payload["paired"]:
        a, b = (totals[pair["id"], config] for config in demo.CONFIGS)
        for field in ("calls_count", "cost_usd", "latency_s"):
            expected = None if a[field] is None or b[field] is None else b[field] - a[field]
            assert pair[f"delta_two_minus_three_{field}"] == expected
    assert [r["calls_count"] for r in payload["summaries"]] == [27, 18]
    assert payload["summaries"][0]["calls_by_tier"] == dict(local=15, flash=9, pro=3)
    assert payload["summaries"][1]["calls_by_tier"] == dict(local=0, flash=15, pro=3)


def test_unknown_not_zero_and_pandas_null(payload):
    for row in payload["rows"]:
        if row["id"] == "unknown_telemetry":
            assert row["cost_usd"] is None and row["latency_s"] is None
            assert row["known_latency_s"] > 0 and row["unknown_latency_count"] > 0
    rows, pairs = demo.comparison_tables(payload)
    assert rows.loc[rows.id == "unknown_telemetry", "cost_usd"].tolist() == [None, None]
    assert pairs.iloc[-1]["delta_two_minus_three_cost_usd"] is None
    json.dumps(payload, allow_nan=False)


def test_fixture_hash_binds_response_and_gold(payload, monkeypatch):
    fixture = deepcopy(payload["fixture"])
    fixture["scenarios"][0]["gold"] = "5"
    monkeypatch.setattr(demo, "fixed_fixture", lambda: fixture)
    changed = demo.run_example()
    assert changed["fixture_sha256"] != payload["fixture_sha256"]
    assert changed["rows"][0]["correct"] is False


def test_override_restored_after_exception(monkeypatch):
    original = demo.cascade.TIERS
    def fail(*args, **kwargs):
        raise RuntimeError("synthetic failure")
    monkeypatch.setattr(demo.cascade, "run_self_consistency_cascade", fail)
    with pytest.raises(RuntimeError, match="synthetic failure"):
        demo.run_example()
    assert demo.cascade.TIERS is original
