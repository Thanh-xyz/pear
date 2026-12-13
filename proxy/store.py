"""SQLite request telemetry for the tutoring proxy."""
from __future__ import annotations

from datetime import datetime, timezone
from math import fsum
from pathlib import Path
import sqlite3
from threading import Lock
from typing import Any

import numpy as np


TIER_NAMES = ("local", "flash", "pro")


class RequestStore:
    def __init__(self, db_path: str | Path):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = Lock()
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                question_hash TEXT NOT NULL,
                tier TEXT NOT NULL,
                cached INTEGER NOT NULL,
                tokens_in INTEGER,
                tokens_out INTEGER,
                thinking_tokens INTEGER,
                cost REAL,
                latency_ms REAL,
                router_ms REAL,
                mode TEXT NOT NULL,
                route_reason TEXT,
                error TEXT
            )
        """)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def __enter__(self) -> RequestStore:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def log_request(
        self,
        *,
        question_hash: str,
        tier: str,
        cached: bool,
        tokens_in: int | None,
        tokens_out: int | None,
        cost: float | None,
        latency_ms: float | None,
        router_ms: float | None,
        thinking_tokens: int | None = None,
        mode: str = "full",
        route_reason: str | None = None,
        error: str | None = None,
        ts: str | None = None,
    ) -> int:
        if ts is None:
            ts = datetime.now(timezone.utc).isoformat()
        with self._lock, self._db:
            cursor = self._db.execute(
                """INSERT INTO requests (
                    ts, question_hash, tier, cached, tokens_in, tokens_out, thinking_tokens,
                    cost, latency_ms, router_ms, mode, route_reason, error
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (ts, question_hash, tier, int(cached), tokens_in, tokens_out, thinking_tokens,
                 cost, latency_ms, router_ms, mode, route_reason, error),
            )
            return cursor.lastrowid

    def get_stats(self, *, always_pro_cost_per_req: float | None = None) -> dict[str, Any]:
        """Include errors in request counts and require known costs for the entire total."""
        counts = dict.fromkeys(TIER_NAMES, 0)
        hits = 0
        costs = []
        latencies = []
        with self._lock:
            for tier, cached, cost, latency in self._db.execute(
                "SELECT tier, cached, cost, latency_ms FROM requests"
            ):
                counts[tier] = counts.get(tier, 0) + 1
                hits += cached
                if cost is not None:
                    costs.append(cost)
                if latency is not None:
                    latencies.append(latency)

        total = sum(counts.values())
        unknown = total - len(costs)
        known_cost = fsum(costs) if costs else None
        total_cost = known_cost if unknown == 0 else None
        p50, p95 = np.percentile(latencies, [50, 95]).tolist() if latencies else (None, None)
        savings = savings_pct = None
        if always_pro_cost_per_req is not None and total_cost is not None and total > 0:
            baseline = always_pro_cost_per_req * total
            savings = baseline - total_cost
            if baseline > 0:
                savings_pct = 100.0 * savings / baseline

        return {
            "total_requests": total,
            "tier_counts": counts,
            "tier_percentages": {
                tier: 100.0 * count / total if total else None for tier, count in counts.items()
            },
            "total_cost_usd": total_cost,
            "known_cost_usd": known_cost,
            "unknown_cost_requests": unknown,
            "latency_ms_p50": p50,
            "latency_ms_p95": p95,
            "cache_hits": hits,
            "cache_hit_rate": hits / total if total else None,
            "estimated_savings_vs_always_pro_usd": savings,
            "estimated_savings_pct": savings_pct,
        }
