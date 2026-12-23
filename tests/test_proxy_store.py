"""Basic offline RequestStore persistence and unknown-telemetry regression."""
from proxy.store import RequestStore


def test_committed_rows_survive_reopen_and_keep_unknown_cost(tmp_path):
    path = tmp_path / "requests.sqlite3"
    with RequestStore(path) as store:
        first = store.log_request(
            question_hash="a", tier="local", cached=True, tokens_in=0,
            tokens_out=0, cost=0, latency_ms=10, router_ms=0,
        )
        second = store.log_request(
            question_hash="b", tier="pro", cached=False, tokens_in=None,
            tokens_out=None, cost=None, latency_ms=30, router_ms=None,
            mode="hint", error="offline synthetic error",
        )
        assert second > first
        assert not store._db.in_transaction
        stats = store.get_stats(always_pro_cost_per_req=1)
    with RequestStore(path) as reopened:
        assert reopened.get_stats(always_pro_cost_per_req=1) == stats
        assert stats["total_requests"] == 2
        assert stats["tier_counts"] == {"local": 1, "flash": 0, "pro": 1}
        assert stats["cache_hit_rate"] == 0.5
        assert stats["known_cost_usd"] == 0
        assert stats["unknown_cost_requests"] == 1
        assert stats["total_cost_usd"] is None
        assert stats["estimated_savings_vs_always_pro_usd"] is None
        assert stats["latency_ms_p50"] == 20
