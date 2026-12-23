"""AP711: real SQLite statement abort and RequestStore transaction recovery.

Presentation only: store accounting and the existing independent row oracle are
imported, not redefined. No HTTP client, app or inference is constructed.
"""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import pandas as pd

from proxy.store import RequestStore
from notebooks.proxy_stats_persistence_view import oracle, reconcile


STAGES = ("before_abort", "after_abort", "after_recovery", "after_reopen")
CASES = tuple((seed, timing) for seed in ("empty", "known", "unknown")
              for timing in ("BEFORE", "AFTER"))
SPEC_SHA256 = hashlib.sha256(json.dumps(CASES).encode()).hexdigest()


def snapshot(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT * FROM requests ORDER BY id").fetchall()


def log(store, name, **changes):
    values = dict(question_hash=name, tier="flash", cached=False,
                  tokens_in=None, tokens_out=0, cost=.25, latency_ms=10,
                  router_ms=None, ts="2026-01-01T00:00:00+00:00")
    values.update(changes)
    return store.log_request(**values)


def assert_accounting(event, rows, stats):
    """Reject counting attempted/failed writes as committed telemetry."""
    assert event["attempted"] == event["successful"] + event["failed"]
    assert event["persisted"] == len(rows) == event["successful"]
    assert not event["in_transaction"]
    assert all(row[2] not in ("must-rollback", "trigger-shadow") for row in rows)
    reconcile(stats, oracle([(r[3], r[4], r[8], r[9]) for r in rows]))


def run_walkthrough():
    results = []
    with TemporaryDirectory(prefix="ap711-") as directory:
        for seed, timing in CASES:
            path = Path(directory) / f"{seed}-{timing}.sqlite3"
            attempted = successful = failed = 0

            def observe(store, stage):
                rows = snapshot(path)  # independent reader: committed rows only
                assert store._db.execute("SELECT * FROM requests ORDER BY id").fetchall() == rows
                stats = store.get_stats(always_pro_cost_per_req=1)
                event = dict(case=f"{seed}-{timing}", stage=stage,
                             attempted=attempted, successful=successful, failed=failed,
                             persisted=len(rows), in_transaction=store._db.in_transaction,
                             review_status="not_reviewed")
                acquired = store._lock.acquire(timeout=1)
                try:
                    assert acquired, "RequestStore retained its lock"
                finally:
                    if acquired:
                        store._lock.release()
                assert_accounting(event, rows, stats)
                result = dict(event=event, rows=rows, stats=stats)
                results.append(result)
                return result

            with RequestStore(path) as store:
                if seed != "empty":
                    attempted += 1
                    log(store, "committed-seed", cost=None if seed == "unknown" else .25)
                    successful += 1
                before = observe(store, "before_abort")
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute(f"""
                        CREATE TRIGGER reject_request {timing} INSERT ON requests
                        WHEN NEW.question_hash = 'must-rollback'
                        BEGIN
                            INSERT INTO requests (ts, question_hash, tier, cached, mode, cost)
                            VALUES ('synthetic', 'trigger-shadow', 'pro', 1, 'full', 99);
                            SELECT RAISE(ABORT, 'AP711 forced INSERT failure');
                        END
                    """)
                attempted += 1
                try:
                    log(store, "must-rollback", tier="pro", cached=True,
                        cost=9, latency_ms=9999)
                except sqlite3.IntegrityError as error:
                    assert "AP711 forced INSERT failure" in str(error)
                    failed += 1
                else:
                    raise AssertionError("SQLite abort did not occur")
                after = observe(store, "after_abort")
                assert after["rows"] == before["rows"]
                assert after["stats"] == before["stats"]
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute("DROP TRIGGER reject_request")
                attempted += 1
                new_id = log(store, "committed-recovery", tier="local", cached=True,
                             cost=0, latency_ms=30)
                successful += 1
                recovered = observe(store, "after_recovery")
                assert recovered["rows"][:-1] == before["rows"]
                assert recovered["rows"][-1][0] == new_id
            with RequestStore(path) as reopened:
                final = observe(reopened, "after_reopen")
                assert final["rows"] == recovered["rows"]
                assert final["stats"] == recovered["stats"]
            assert snapshot(path) == final["rows"]
    return results


def rendered_tables(results):
    events, metrics, rows = [], [], []

    def text(value):
        return "NULL" if value is None else str(value)

    for result in results:
        event, stats = result["event"], result["stats"]
        events.append({k: text(v) for k, v in event.items()})
        for metric, value in stats.items():
            values = value.items() if isinstance(value, dict) else [("all", value)]
            for tier, measurement in values:
                metrics.append(dict(case=event["case"], stage=event["stage"],
                                    metric=metric, tier=tier, value=text(measurement)))
        for row in result["rows"]:
            rows.append(dict(case=event["case"], stage=event["stage"], id=row[0],
                             question_hash=row[2], tier=row[3], cached=row[4],
                             cost_usd=text(row[8]), latency_ms=text(row[9])))
    return {name: pd.DataFrame(data).to_html(index=False, table_id=name, escape=True)
            for name, data in (("events", events), ("metrics", metrics), ("snapshots", rows))}
