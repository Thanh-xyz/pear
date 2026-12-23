"""Synthetic RequestStore pooling evidence, with no inference or network access.

Run: .venv/bin/python -m examples.proxy_pooled_percentiles_offline
"""
from __future__ import annotations

import json
from math import floor
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from proxy.store import RequestStore


def linear_percentile(values: list[float], percentile: float) -> float | None:
    """Independent sorted-list oracle: rank=(n-1)*p/100, linear interpolation."""
    if not 0 <= percentile <= 100:
        raise ValueError("percentile must be in [0, 100]")
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * percentile / 100
    lower = floor(rank)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (rank - lower)


def synthetic_batches(*, missing: bool = False) -> list[list[float | None]]:
    """Unequal batch sizes, each with a long tail; units are synthetic ms."""
    batches = [[10.0, 20.0, 1000.0], [30.0] * 8 + [60.0, 2000.0]]
    if missing:
        batches[0].extend([None, None])
        batches[1].append(None)
    return batches


def _snapshot(path: Path, rows: list[float | None]) -> dict:
    # Caller owns a fresh temporary directory; never touch a collection ledger.
    if path.exists():
        raise FileExistsError(path)
    with RequestStore(path) as store:
        for index, latency in enumerate(rows):
            store.log_request(
                question_hash=f"AP330-synthetic-{index}", tier="local",
                cached=False, tokens_in=None, tokens_out=None, cost=None,
                latency_ms=latency, router_ms=None,
                ts="2026-01-01T00:00:00+00:00",
            )
        stats = store.get_stats()
    # /stats has no latency-coverage field: count observations independently.
    db = sqlite3.connect(path)
    try:
        requests, observed = db.execute(
            "SELECT COUNT(*), COUNT(latency_ms) FROM requests"
        ).fetchone()
    finally:
        db.close()
    return {"request_count": requests, "latency_observed_count": observed,
            "stats": stats}


def compare_batches(root: Path, batches: list[list[float | None]]) -> dict:
    """Persist individual batches AND all request rows in separate fresh stores."""
    if not batches:
        raise ValueError("at least one batch is required")
    batch_results = [_snapshot(root / f"batch-{i}.sqlite3", rows)
                     for i, rows in enumerate(batches)]
    rows = [value for batch in batches for value in batch]
    pooled = _snapshot(root / "pooled.sqlite3", rows)
    observed = [value for value in rows if value is not None]
    comparisons = {}
    for percentile in (50, 95):
        key = f"latency_ms_p{percentile}"
        values = [batch["stats"][key] for batch in batch_results]
        comparable = all(value is not None for value in values)
        total = len(rows)
        comparisons[key] = {
            "oracle": linear_percentile(observed, percentile),
            "pooled": pooled["stats"][key],
            "batch_mean": sum(values) / len(values) if comparable else None,
            "request_weighted_batch_mean": (
                sum(value * len(batch) for value, batch in zip(values, batches)) / total
                if comparable and total else None
            ),
        }
    return {"batches": batch_results, "pooled": pooled, "comparisons": comparisons}


def run_example(root: Path) -> dict:
    """All stores are rooted under the caller's owned temporary directory."""
    return {
        "complete": compare_batches(root / "complete", synthetic_batches()),
        "missing": compare_batches(root / "missing", synthetic_batches(missing=True)),
        "all_missing": compare_batches(root / "all-missing", [[None] * 2, [None] * 5]),
    }


def main() -> None:
    with TemporaryDirectory(prefix="AP330-percentiles-") as directory:
        results = run_example(Path(directory))
    print(json.dumps(results, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
