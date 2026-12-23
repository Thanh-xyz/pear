"""Offline RequestStore contracts and adversarial legacy SQLite telemetry."""
import json
import sqlite3
import sys

import pytest

from proxy.store import RequestStore


def _request(store, **changes):
    values = dict(question_hash="offline", tier="flash", cached=False,
                  tokens_in=None, tokens_out=0, thinking_tokens=None,
                  cost=None, latency_ms=None, router_ms=0)
    values.update(changes)
    return store.log_request(**values)


@pytest.mark.parametrize("field,invalid", [
    *[("tier", value) for value in (None, "auto", 1, [], True)],
    *[("cached", value) for value in (None, 0, 1, "false", [])],
    *[("mode", value) for value in (None, "other", 1, [], True)],
    *[(field, value) for field in ("tokens_in", "tokens_out", "thinking_tokens")
      for value in (True, False, -1, 1.0, "1", float("nan"), float("inf"), 2**63)],
    *[(field, value) for field in ("cost", "latency_ms", "router_ms")
      for value in (True, False, -1, "1", float("nan"), float("inf"), -float("inf"), 10**400)],
])
def test_reject_before_insert(tmp_path, field, invalid):
    with RequestStore(tmp_path / "requests.db") as store:
        _request(store, cost=0)
        with pytest.raises(ValueError, match=field):
            _request(store, **{field: invalid})
        assert store.get_stats()["total_requests"] == 1


def test_none_zero_and_max_integer_roundtrip(tmp_path):
    path = tmp_path / "requests.db"
    with RequestStore(path) as store:
        _request(store, tokens_out=2**63 - 1, mode="hint")
        _request(store, tokens_in=0, thinking_tokens=0, cost=0, latency_ms=0, cached=True)
        stats = store.get_stats()
    with sqlite3.connect(path) as db:
        rows = db.execute("SELECT tokens_in, tokens_out, thinking_tokens, cost, latency_ms FROM requests ORDER BY id").fetchall()
    assert rows == [(None, 2**63 - 1, None, None, None), (0, 0, 0, 0.0, 0.0)]
    assert stats["total_cost_usd"] is None
    assert stats["known_cost_usd"] == 0
    assert stats["unknown_cost_requests"] == 1
    assert stats["latency_ms_p50"] == 0
    assert stats["cache_hit_rate"] == 0.5


def test_legacy_invalid_measurements_are_unknown_without_mutation(tmp_path):
    path = tmp_path / "legacy.db"
    bad_values = [None, -1, float("nan"), float("inf"), -float("inf"), "bad", b"bad"]
    with RequestStore(path) as store:
        _request(store, cost=0.25, latency_ms=10, cached=True)
    with sqlite3.connect(path) as db:
        for value in bad_values:
            db.execute("""INSERT INTO requests (ts, question_hash, tier, cached, mode, cost, latency_ms, router_ms)
                          VALUES ('old', 'legacy', 'pro', 0, 'full', ?, ?, ?)""", (value, value, value))
        before = db.execute("SELECT * FROM requests").fetchall()
    with RequestStore(path) as store:
        stats = store.get_stats(always_pro_cost_per_req=1)
    json.dumps(stats, allow_nan=False)
    assert stats["total_requests"] == 8
    assert stats["tier_counts"] == {"local": 0, "flash": 1, "pro": 7}
    assert stats["unknown_cost_requests"] == 7
    assert stats["known_cost_usd"] == 0.25
    assert stats["total_cost_usd"] is None
    assert stats["latency_ms_p50"] == stats["latency_ms_p95"] == 10
    assert stats["cache_hits"] == 1
    assert stats["cache_hit_rate"] == 1 / 8
    assert stats["estimated_savings_pct"] is None
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT * FROM requests").fetchall() == before


def test_cost_sum_overflow_is_unknown_not_infinity(tmp_path):
    with RequestStore(tmp_path / "requests.db") as store:
        for _ in range(2):
            _request(store, cost=sys.float_info.max, latency_ms=sys.float_info.max)
        stats = store.get_stats(always_pro_cost_per_req=1)
    json.dumps(stats, allow_nan=False)
    assert stats["total_requests"] == 2
    assert stats["unknown_cost_requests"] == 0  # Rows known; aggregate unrepresentable.
    for key in ("known_cost_usd", "total_cost_usd", "estimated_savings_pct",
                "estimated_savings_vs_always_pro_usd"):
        assert stats[key] is None
    assert stats["latency_ms_p50"] == sys.float_info.max
    assert stats["latency_ms_p95"] == sys.float_info.max


@pytest.mark.parametrize("baseline", [True, -1, "1", float("nan"), float("inf"), 10**400, sys.float_info.max])
def test_invalid_or_overflowed_baseline_has_unknown_savings(tmp_path, baseline):
    with RequestStore(tmp_path / "requests.db") as store:
        _request(store, cost=1)
        _request(store, cost=1)
        stats = store.get_stats(always_pro_cost_per_req=baseline)
    json.dumps(stats, allow_nan=False)
    assert stats["total_cost_usd"] == 2
    assert stats["estimated_savings_vs_always_pro_usd"] is None
    assert stats["estimated_savings_pct"] is None


def test_extreme_valid_measurements_and_percentage_overflow(tmp_path):
    with RequestStore(tmp_path / "requests.db") as store:
        _request(store, cost=sys.float_info.max, latency_ms=0)
        _request(store, cost=0, latency_ms=sys.float_info.max)
        stats = store.get_stats(always_pro_cost_per_req=1e-300)
    json.dumps(stats, allow_nan=False)
    assert stats["total_cost_usd"] == sys.float_info.max
    assert stats["estimated_savings_vs_always_pro_usd"] == -sys.float_info.max
    assert stats["estimated_savings_pct"] is None
    assert stats["latency_ms_p50"] == pytest.approx(sys.float_info.max / 2)


def test_large_finite_percentage_does_not_overflow_intermediate(tmp_path):
    with RequestStore(tmp_path / "requests.db") as store:
        _request(store, cost=0)
        stats = store.get_stats(always_pro_cost_per_req=1e308)
    assert stats["estimated_savings_pct"] == 100
