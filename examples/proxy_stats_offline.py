"""Reconcile GET /stats against hand-worked synthetic ledgers, without inference.

Run: .venv/bin/python -m examples.proxy_stats_offline
Imports are inert; SQLite and the in-process HTTP client are created only on run.
"""
from __future__ import annotations

import json
from math import isclose
from typing import Any


def ledger(*, missing: bool = False) -> list[dict[str, Any]]:
    """Six synthetic logged requests, including two cache hits and one error.

    Zero costs/latencies are deliberately measured zeros, not missing values.
    No model, cache lookup or provider billing is exercised by these records.
    """
    rows = [
        dict(tier="local", cached=False, cost=0.0, latency_ms=0.0),
        dict(tier="flash", cached=False, cost=0.01, latency_ms=10.0),
        dict(tier="pro", cached=False, cost=0.03, latency_ms=20.0),
        dict(tier="local", cached=True, cost=0.0, latency_ms=30.0),
        dict(tier="flash", cached=True, cost=0.02, latency_ms=40.0),
        dict(tier="pro", cached=False, cost=0.04, latency_ms=50.0,
             error="synthetic_error"),
    ]
    if missing:
        rows[-1].update(cost=None, latency_ms=None)
    return rows


def expected_stats(case: str) -> dict[str, Any]:
    """Independent hand ledger; do not derive these values using store logic."""
    if case not in ("complete", "missing", "no_baseline", "zero_baseline", "empty"):
        raise ValueError(f"Unknown fixture: {case}")
    expected = {
        "total_requests": 6,
        "tier_counts": {"local": 2, "flash": 2, "pro": 2},
        "tier_percentages": {"local": 100 / 3, "flash": 100 / 3, "pro": 100 / 3},
        "total_cost_usd": 0.10,
        "known_cost_usd": 0.10,
        "unknown_cost_requests": 0,
        "latency_ms_p50": 25.0,
        "latency_ms_p95": 47.5,
        "cache_hits": 2,
        "cache_hit_rate": 1 / 3,
        "estimated_savings_vs_always_pro_usd": 0.20,
        "estimated_savings_pct": 200 / 3,
    }
    if case == "missing":
        expected.update(total_cost_usd=None, known_cost_usd=0.06,
                        unknown_cost_requests=1, latency_ms_p50=20.0,
                        latency_ms_p95=38.0,
                        estimated_savings_vs_always_pro_usd=None,
                        estimated_savings_pct=None)
    elif case == "no_baseline":
        expected.update(estimated_savings_vs_always_pro_usd=None,
                        estimated_savings_pct=None)
    elif case == "zero_baseline":
        expected.update(estimated_savings_vs_always_pro_usd=-0.10,
                        estimated_savings_pct=None)
    elif case == "empty":
        expected.update(total_requests=0,
                        tier_counts={"local": 0, "flash": 0, "pro": 0},
                        tier_percentages={"local": None, "flash": None, "pro": None},
                        total_cost_usd=None, known_cost_usd=None,
                        latency_ms_p50=None, latency_ms_p95=None,
                        cache_hits=0, cache_hit_rate=None,
                        estimated_savings_vs_always_pro_usd=None,
                        estimated_savings_pct=None)
    return expected


def reconcile(actual: Any, expected: Any, path: str = "stats") -> None:
    """Compare all keys, preserving null and integer contracts; tolerate float roundoff."""
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), path
        for key, value in expected.items():
            reconcile(actual[key], value, f"{path}.{key}")
    elif isinstance(expected, float):
        assert type(actual) in (int, float) and isclose(
            actual, expected, rel_tol=1e-12, abs_tol=1e-12
        ), f"{path}: {actual!r} != {expected!r}"
    else:
        assert type(actual) is type(expected) and actual == expected, path


def run_example() -> dict[str, Any]:
    """Use a fresh owned :memory: store per fixture and TestClient's ASGI transport."""
    from fastapi.testclient import TestClient
    from proxy.app import create_app
    from proxy.store import RequestStore

    results = {}
    for case in ("complete", "missing", "no_baseline", "zero_baseline", "empty"):
        rows = [] if case == "empty" else ledger(missing=case == "missing")
        baseline = {"no_baseline": None, "zero_baseline": 0.0}.get(case, 0.05)
        with RequestStore(":memory:") as store:
            for index, row in enumerate(rows):
                store.log_request(
                    question_hash=f"synthetic-{index}", tokens_in=None,
                    tokens_out=None, router_ms=None,
                    ts="2026-01-01T00:00:00+00:00", **row,
                )
            with TestClient(create_app(
                store=store, always_pro_cost_per_req=baseline
            )) as client:
                response = client.get("/stats")
                response.raise_for_status()
                actual = response.json()
        expected = expected_stats(case)
        reconcile(actual, expected)
        results[case] = dict(ledger=rows, assumed_pro_cost_per_request_usd=baseline,
                             expected=expected, actual=actual)
    # Reject NaN/Infinity rather than emitting non-standard JSON.
    json.dumps(results, allow_nan=False)
    return results


def main() -> None:
    print(json.dumps(run_example(), indent=2, allow_nan=False, sort_keys=True))


if __name__ == "__main__":
    main()
