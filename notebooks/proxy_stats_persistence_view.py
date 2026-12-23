"""Synthetic presentation adapter; production accounting stays in proxy.store."""
from __future__ import annotations

from collections import Counter
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import pandas as pd
from fastapi.testclient import TestClient

from proxy.app import create_app
from proxy.store import RequestStore


CASES = {
    "empty": [],
    "zero": [("local", False, 0, 0)],
    "unknown": [("pro", False, None, None)],
    "mixed": [("local", True, 0, 0), ("flash", False, .25, 10),
              ("pro", False, None, None)],
    "complete": [("local", True, 0, 0), ("flash", False, .25, 10),
                 ("pro", False, .75, 30)],
}
APPEND = ("local", True, 0, 50)
STAGES = ("before_close", "after_reopen", "after_append", "after_second_reopen")
LEDGER_SHA256 = hashlib.sha256(json.dumps(
    {"cases": CASES, "append": APPEND}, sort_keys=True
).encode()).hexdigest()


def oracle(rows):
    """Independent ledger oracle, not a production helper or NumPy percentile."""
    n = len(rows)
    counts = Counter(row[0] for row in rows)
    hits = sum(row[1] for row in rows)
    costs = [row[2] for row in rows if row[2] is not None]
    values = sorted(row[3] for row in rows if row[3] is not None)

    def quantile(q):
        if not values:
            return None
        position = (len(values) - 1) * q
        lo, hi = math.floor(position), math.ceil(position)
        return values[lo] + (values[hi] - values[lo]) * (position - lo)

    known = sum(costs) if costs else None
    unknown = n - len(costs)
    total = known if not unknown else None
    savings = n - total if n and total is not None else None
    return {
        "total_requests": n,
        "tier_counts": {tier: counts[tier] for tier in ("local", "flash", "pro")},
        "tier_percentages": {tier: 100 * counts[tier] / n if n else None
                             for tier in ("local", "flash", "pro")},
        "cache_hits": hits, "cache_hit_rate": hits / n if n else None,
        "known_cost_usd": known, "total_cost_usd": total,
        "unknown_cost_requests": unknown,
        "latency_ms_p50": quantile(.5), "latency_ms_p95": quantile(.95),
        "estimated_savings_vs_always_pro_usd": savings,
        "estimated_savings_pct": 100 * savings / n if savings is not None else None,
    }


def reconcile(actual, expected):
    assert actual.keys() == expected.keys()
    for key, value in expected.items():
        if isinstance(value, dict):
            reconcile(actual[key], value)
        elif value is None:
            assert actual[key] is None, key
        else:
            assert math.isclose(actual[key], value, rel_tol=1e-12, abs_tol=1e-12), key


def _log(store, row, index):
    tier, cached, cost, latency = row
    return store.log_request(
        question_hash=f"AP697-synthetic-{index}", tier=tier, cached=cached,
        cost=cost, latency_ms=latency, tokens_in=None, tokens_out=0,
        router_ms=None, ts="2026-01-01T00:00:00+00:00",
    )


def _snapshot(path):
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute("SELECT * FROM requests ORDER BY id").fetchall()


def _read(store, rows):
    # Explicit injected store: /stats never constructs an inference pipeline.
    with TestClient(create_app(store=store, always_pro_cost_per_req=1)) as client:
        response = client.get("/stats")
        response.raise_for_status()
        actual = response.json()
        reconcile(actual, oracle(rows))
        assert client.get("/stats").json() == actual
    return actual


def run_walkthrough():
    """Four visible checkpoints per ledger, all DB files scoped to TemporaryDirectory."""
    results = {}
    with TemporaryDirectory(prefix="ap697-") as directory:
        for case, rows in CASES.items():
            path = Path(directory) / f"{case}.sqlite3"
            observations = []
            snapshots = []
            with RequestStore(path) as first:
                for index, row in enumerate(rows):
                    _log(first, row, index)
                observations.append(_read(first, rows))
                snapshots.append(_snapshot(path))
            with RequestStore(path) as second:
                observations.append(_read(second, rows))
                snapshots.append(_snapshot(path))
                assert snapshots[1] == snapshots[0]
                new_id = _log(second, APPEND, len(rows))
                observations.append(_read(second, rows + [APPEND]))
                snapshots.append(_snapshot(path))
                assert snapshots[2][:-1] == snapshots[0]
                assert snapshots[2][-1][0] == new_id
                assert new_id > max((r[0] for r in snapshots[0]), default=0)
            with RequestStore(path) as third:
                observations.append(_read(third, rows + [APPEND]))
                snapshots.append(_snapshot(path))
            assert snapshots[3] == snapshots[2]
            assert len(snapshots[3]) == len(rows) + 1
            assert sum(r[2] == f"AP697-synthetic-{len(rows)}" for r in snapshots[3]) == 1
            results[case] = {"stats": observations, "snapshots": snapshots}
    return results


def _text(value):
    return "NULL" if value is None else format(value, ".12g")


def rendered_tables(results):
    """Explicit strings avoid pandas silently turning None into 0 or NaN."""
    metrics, tiers, ledgers = [], [], []
    labels = {
        "total_requests": "requests (count)", "cache_hits": "cache hits (count)",
        "cache_hit_rate": "hit rate (hits/all requests)",
        "known_cost_usd": "known subtotal (USD)", "total_cost_usd": "total (USD; NULL=unknown)",
        "unknown_cost_requests": "unknown cost (requests)",
        "latency_ms_p50": "p50 (ms; known latencies)",
        "latency_ms_p95": "p95 (ms; known latencies)",
        "estimated_savings_vs_always_pro_usd": "savings (USD; synthetic baseline)",
        "estimated_savings_pct": "savings (% of baseline)",
    }
    for case, result in results.items():
        for stage, stats, snapshot in zip(STAGES, result["stats"], result["snapshots"]):
            metrics.append({"case": case, "stage": stage,
                            **{label: _text(stats[key]) for key, label in labels.items()},
                            "latency denominator (requests)": str(sum(r[9] is not None for r in snapshot))})
            for tier in ("local", "flash", "pro"):
                tiers.append({"case": case, "stage": stage, "tier": tier,
                              "requests (count)": str(stats["tier_counts"][tier]),
                              "share (% of all requests)": _text(stats["tier_percentages"][tier])})
        for row in result["snapshots"][-1]:
            ledgers.append({"case": case, "id": str(row[0]), "synthetic request": row[2],
                            "cost (USD; SQL NULL preserved)": _text(row[8]),
                            "latency (ms; SQL NULL preserved)": _text(row[9])})
    return {name: pd.DataFrame(rows).to_html(index=False, table_id=name, escape=True)
            for name, rows in (("metrics", metrics), ("tiers", tiers), ("ledger", ledgers))}
