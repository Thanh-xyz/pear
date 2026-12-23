"""Synthetic-only timeout survivorship illustration; never dispatches requests."""
from __future__ import annotations

import argparse
import json
import math
from numbers import Real
from pathlib import Path

import pandas as pd


def synthetic_fixture() -> dict:
    """Two configurations, exactly the same eight synthetic request IDs."""
    records = []
    fast = [("success", 10), ("success", 20), *[("timeout", 1000)] * 4,
            ("transport_error", 5), ("success", None)]
    reliable = [("success", t) for t in (100, 120, 140, 160, 180, 200)]
    reliable += [("transport_error", 5), ("success", None)]
    for config, attempts in (("timeout_heavy", fast), ("reliable", reliable)):
        for i, (status, elapsed) in enumerate(attempts):
            records.append(dict(
                id=f"synthetic-{i:03d}", config_name=config,
                transport_status=status, elapsed_ms=elapsed,
                correct=(i != 1) if status == "success" else None,
                cost_usd=None if status == "timeout" else
                (0.01 if status == "success" else 0.002),
            ))
    return {"fixture_kind": "synthetic_timeout_bias_v1", "records": records}


def _number(value, field):
    if value is None:
        return None
    if (isinstance(value, bool) or not isinstance(value, Real)
            or not math.isfinite(value) or value < 0):
        raise ValueError(f"{field} must be finite, nonnegative numeric or null")
    return float(value)


def _quantile(values, q):
    return None if not values else float(pd.Series(values).quantile(q, interpolation="linear"))


def summarize_fixture(fixture: dict) -> dict:
    """Validate paired IDs, then summarize fixed elapsed observations in ms.

    A success means transport completion, not a correct answer. Timeout elapsed
    is censored waiting time, never an imputed completion duration.
    """
    if not isinstance(fixture, dict) or fixture.get("fixture_kind") != "synthetic_timeout_bias_v1":
        raise ValueError("explicit synthetic fixture_kind required; not a production log reader")
    rows = fixture.get("records")
    if not isinstance(rows, list):
        raise ValueError("records must be a list")
    groups, seen = {}, set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("record must be an object")
        for field in ("id", "config_name"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"{field} must be a nonempty string")
        key = (row["config_name"], row["id"])
        if key in seen:
            raise ValueError("duplicate config/ID attempt")
        seen.add(key)
        status = row.get("transport_status")
        if status not in ("success", "timeout", "transport_error"):
            raise ValueError("invalid transport_status")
        correct = row.get("correct")
        if correct is not None and not isinstance(correct, bool):
            raise ValueError("correct must be boolean or null")
        if status != "success" and correct is not None:
            raise ValueError("noncompleted attempts must remain ungraded")
        item = dict(row, elapsed_ms=_number(row.get("elapsed_ms"), "elapsed_ms"),
                    cost_usd=_number(row.get("cost_usd"), "cost_usd"))
        groups.setdefault(row["config_name"], []).append(item)
    id_sets = [{r["id"] for r in group} for group in groups.values()]
    if id_sets and any(ids != id_sets[0] for ids in id_sets):
        raise ValueError("configurations must contain exactly the same paired IDs")
    summaries = []
    for config, group in sorted(groups.items()):
        completed = [r for r in group if r["transport_status"] == "success"]
        observed = [r["elapsed_ms"] for r in group if r["elapsed_ms"] is not None]
        success_times = [r["elapsed_ms"] for r in completed if r["elapsed_ms"] is not None]
        costs = [r["cost_usd"] for r in sorted(group, key=lambda r: r["id"])
                 if r["cost_usd"] is not None]
        graded = [r["correct"] for r in completed if r.get("correct") is not None]
        n = len(group)
        summaries.append(dict(
            config_name=config, n_attempted=n, n_completed=len(completed),
            completion_rate=len(completed) / n,
            n_timeout=sum(r["transport_status"] == "timeout" for r in group),
            n_transport_error=sum(r["transport_status"] == "transport_error" for r in group),
            n_latency_known=len(observed), n_latency_unknown=n - len(observed),
            n_success_latency_known=len(success_times),
            n_timeout_elapsed_known=sum(r["transport_status"] == "timeout" and
                                        r["elapsed_ms"] is not None for r in group),
            success_only_p50_ms=_quantile(success_times, .5),
            success_only_p95_ms=_quantile(success_times, .95),
            observed_attempt_elapsed_p50_ms=_quantile(observed, .5),
            observed_attempt_elapsed_p95_ms=_quantile(observed, .95),
            n_correctness_known=len(graded), n_correct=sum(graded),
            accuracy_graded_completed=sum(graded) / len(graded) if graded else None,
            n_cost_known=len(costs), n_cost_unknown=n - len(costs),
            known_cost_subtotal_usd=math.fsum(costs) if costs else None,
            total_cost_usd=math.fsum(costs) if len(costs) == n else None,
        ))
    return dict(
        fixture_kind=fixture["fixture_kind"], official_benchmark=False,
        latency_unit="ms", quantile_method="linear (pandas)",
        warning="Timeout elapsed is right-censored waiting time, not completion latency. "
                "Observed-attempt quantiles exclude unknown measurements and mix outcomes; "
                "they do not estimate uncensored completion latency or an SLA.",
        summaries=summaries,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, help="Explicit synthetic JSON envelope only")
    args = parser.parse_args(argv)
    fixture = json.loads(args.fixture.read_text()) if args.fixture else synthetic_fixture()
    print(json.dumps(summarize_fixture(fixture), indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
