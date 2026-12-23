"""SQLite request telemetry for the tutoring proxy."""
from __future__ import annotations

from datetime import datetime, timezone
from math import fsum, isfinite
from pathlib import Path
import sqlite3
from threading import Lock
from typing import Any

import numpy as np


TIER_NAMES = ("local", "flash", "pro")


def _measurement(value: Any) -> float | None:
    """Normalize usable telemetry; legacy SQLite values may have arbitrary types."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except (OverflowError, ValueError):
        return None
    return value if isfinite(value) and value >= 0 else None


def _finite_sum(values: list[float]) -> float | None:
    if not values:
        return None
    try:
        result = fsum(values)
    except OverflowError:
        return None
    return result if isfinite(result) else None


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
        """Reject invalid telemetry before INSERT; missing values remain SQL NULL.

        Tokens must fit SQLite's signed INTEGER; measurements accept only finite,
        nonnegative Python int/float values (not bool). Invalid input raises ValueError.
        Required text must be nonblank; optional text accepts strings (including
        empty markers) or None. Text is preserved, not coerced or date-parsed.
        """
        for name, value in (("question_hash", question_hash), ("ts", ts)):
            if name == "ts" and value is None:
                continue
            if not isinstance(value, str) or not str.strip(value):
                raise ValueError(f"{name} must be a nonblank string")
        for name, value in (("route_reason", route_reason), ("error", error)):
            if value is not None and not isinstance(value, str):
                raise ValueError(f"{name} must be a string or None")
        if not isinstance(tier, str) or tier not in TIER_NAMES:
            raise ValueError(f"tier must be one of {TIER_NAMES}")
        if not isinstance(cached, bool):
            raise ValueError("cached must be bool")
        if not isinstance(mode, str) or mode not in ("full", "hint"):
            raise ValueError("mode must be full or hint")
        for name, value in (("tokens_in", tokens_in), ("tokens_out", tokens_out),
                            ("thinking_tokens", thinking_tokens)):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int)
                or not 0 <= value <= 2**63 - 1
            ):
                raise ValueError(f"{name} must be a nonnegative SQLite integer or None")
        measurements = []
        for name, value in (("cost", cost), ("latency_ms", latency_ms), ("router_ms", router_ms)):
            normalized = _measurement(value)
            if value is not None and normalized is None:
                raise ValueError(f"{name} must be finite and nonnegative or None")
            measurements.append(normalized)
        cost, latency_ms, router_ms = measurements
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
                # Corrupt legacy flags must not inflate hits or change the denominator.
                hits += int(cached == 1)
                valid_cost = _measurement(cost)
                valid_latency = _measurement(latency)
                if valid_cost is not None:
                    costs.append(valid_cost)
                if valid_latency is not None:
                    latencies.append(valid_latency)

        total = sum(counts.values())
        unknown = total - len(costs)
        # Overflow of valid costs is an unknown aggregate, not missing row telemetry.
        known_cost = _finite_sum(costs)
        total_cost = known_cost if unknown == 0 else None
        p50, p95 = np.percentile(latencies, [50, 95]).tolist() if latencies else (None, None)
        savings = savings_pct = None
        per_req = _measurement(always_pro_cost_per_req)
        if per_req is not None and total_cost is not None and total > 0:
            baseline = per_req * total
            if isfinite(baseline):
                savings = baseline - total_cost
                if baseline > 0:
                    # Divide before multiplying to avoid a spurious intermediate overflow.
                    percentage = (savings / baseline) * 100.0
                    savings_pct = percentage if isfinite(percentage) else None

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
