"""AP373: real SQLite INSERT failures, rollback, and same-store recovery."""
from contextlib import closing
import sqlite3

import pytest

from proxy.store import RequestStore


def _log(store, question_hash, **changes):
    values = dict(
        question_hash=question_hash, tier="flash", cached=False,
        tokens_in=None, tokens_out=0, thinking_tokens=None,
        cost=0.25, latency_ms=10, router_ms=None,
        ts="2026-01-01T00:00:00+00:00",
    )
    values.update(changes)
    return store.log_request(**values)


def _rows(path):
    # A separate connection sees only committed rows; close it explicitly.
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT * FROM requests ORDER BY id").fetchall()


def _assert_lock_released(store):
    # A bounded acquisition fails rather than hanging the regression suite.
    acquired = store._lock.acquire(timeout=1)
    try:
        assert acquired, "log_request retained its lock after SQLite exception"
    finally:
        if acquired:
            store._lock.release()


@pytest.mark.parametrize("seed", ["empty", "known", "unknown"])
@pytest.mark.parametrize("timing", ["BEFORE", "AFTER"])
def test_sqlite_abort_rolls_back_and_store_recovers(tmp_path, seed, timing):
    path = tmp_path / "requests.sqlite3"
    with RequestStore(path) as store:
        if seed != "empty":
            _log(store, "committed-seed", cost=None if seed == "unknown" else 0.25)
        baseline = store.get_stats(always_pro_cost_per_req=1)
        committed_before = _rows(path)

        # AFTER exercises failure after the outer row has actually been inserted.
        # The shadow INSERT is also part of the failing statement's transaction.
        # Even BEFORE has performed a real write before RAISE(ABORT) executes.
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(f"""
                CREATE TRIGGER reject_request {timing} INSERT ON requests
                WHEN NEW.question_hash = 'must-rollback'
                BEGIN
                    INSERT INTO requests (ts, question_hash, tier, cached, mode, cost)
                    VALUES ('synthetic', 'trigger-shadow', 'pro', 1, 'full', 99);
                    SELECT RAISE(ABORT, 'AP373 forced INSERT failure');
                END
            """)

        # All inputs pass public prevalidation; only SQLite raises this error.
        with pytest.raises(sqlite3.IntegrityError, match="AP373 forced INSERT failure"):
            _log(store, "must-rollback", tier="pro", cached=True,
                 cost=9, latency_ms=9999)

        _assert_lock_released(store)
        # ABORT alone undoes the statement but leaves a transaction active.
        # This assertion specifically requires RequestStore's context rollback.
        assert not store._db.in_transaction
        assert store.get_stats(always_pro_cost_per_req=1) == baseline
        assert _rows(path) == committed_before
        assert store._db.execute(
            "SELECT * FROM requests ORDER BY id"
        ).fetchall() == committed_before

        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DROP TRIGGER reject_request")

        # The same instance/connection must remain writable after the exception.
        recovered_id = _log(store, "committed-recovery", tier="local", cached=True,
                            cost=0, latency_ms=30)
        _assert_lock_released(store)
        assert not store._db.in_transaction
        recovered = store.get_stats(always_pro_cost_per_req=1)
        n = 1 if seed == "empty" else 2
        known = 0.25 if seed == "known" else 0
        unknown = int(seed == "unknown")
        assert recovered["total_requests"] == n
        assert recovered["tier_counts"] == {
            "local": 1, "flash": int(seed != "empty"), "pro": 0,
        }
        assert recovered["tier_percentages"] == {
            "local": 100 / n, "flash": 100 * (n - 1) / n, "pro": 0,
        }
        assert recovered["cache_hits"] == 1
        assert recovered["cache_hit_rate"] == 1 / n
        assert recovered["known_cost_usd"] == known
        assert recovered["unknown_cost_requests"] == unknown
        assert recovered["total_cost_usd"] == (None if unknown else known)
        assert recovered["latency_ms_p50"] == (30 if n == 1 else 20)
        assert recovered["latency_ms_p95"] == pytest.approx(30 if n == 1 else 29)
        assert recovered["estimated_savings_vs_always_pro_usd"] == (
            None if unknown else n - known
        )
        assert recovered["estimated_savings_pct"] == (
            None if unknown else 100 * (n - known) / n
        )
        committed_after = _rows(path)
        assert [row[2] for row in committed_after] == (
            ([] if seed == "empty" else ["committed-seed"]) + ["committed-recovery"]
        )
        assert committed_after[-1][0] == recovered_id

    with RequestStore(path) as reopened:
        assert reopened.get_stats(always_pro_cost_per_req=1) == recovered
        assert reopened._db.execute(
            "SELECT * FROM requests ORDER BY id"
        ).fetchall() == committed_after
    assert _rows(path) == committed_after
