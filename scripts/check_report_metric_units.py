"""Explicit-unit offline reconciliation; never infer a unit from a value."""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping, Sequence
import json
import math
from pathlib import Path
import re

if __package__ in (None, ""):
    from check_report_numbers import parse_markdown_number
else:
    from .check_report_numbers import parse_markdown_number


# Dimension and multiplier to canonical s, fraction, USD/request respectively.
UNITS = {
    "s": ("duration", 1.0),
    "ms": ("duration", 0.001),
    "fraction": ("ratio", 1.0),
    "percent": ("ratio", 0.01),
    "USD/request": ("cost_per_request", 1.0),
    "USD_per_1000_requests": ("cost_per_request", 0.001),
    "USD/1000 requests": ("cost_per_request", 0.001),
}
_NUMBER = re.compile(r"[+-]?(?:\d[\d,.]*|\.\d+)(?:[eE][+-]?\d+)?\Z")
_PENDING = re.compile(r"\bPENDING(?:_[A-Z0-9_]+)?\b|\bTODO\b")


def _measurement(item: object, metrics: Mapping) -> tuple[str, str, float | None, str]:
    if not isinstance(item, Mapping):
        return "FAIL", "invalid_measurement", None, ""
    metric = item.get("metric")
    if not isinstance(metric, str) or metric not in metrics:
        return "unresolved", "unknown_metric", None, ""
    unit = item.get("unit")
    if not isinstance(unit, str) or unit not in UNITS:
        return "unresolved", "missing_or_unknown_unit", None, metric
    dimension, scale = UNITS[unit]
    if dimension != metrics[metric]:
        return "FAIL", "incompatible_dimension", None, metric
    raw = item.get("value")
    if raw is None or (isinstance(raw, str) and (
        _PENDING.search(raw) or raw.strip() in ("", "unknown", "null")
    )):
        return "unresolved", "missing_or_pending_value", None, metric
    if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
        return "FAIL", "invalid_value", None, metric
    # Values carry no units: reject symbols that the legacy parser would strip.
    text = str(raw).strip().strip("`").strip("*").strip("_").strip()
    if not _NUMBER.fullmatch(text):
        return "FAIL", "invalid_or_nonfinite_value", None, metric
    number = parse_markdown_number(text)
    if number is None:
        return "FAIL", "invalid_or_nonfinite_value", None, metric
    canonical = number * scale
    if not math.isfinite(canonical):
        return "FAIL", "invalid_or_nonfinite_value", None, metric
    if number != 0 and canonical == 0:
        return "FAIL", "canonical_underflow", None, metric
    return "PASS", "parsed", canonical, metric


def check_metric_units(document: Mapping, *, rel_tol: float = 1e-9,
                       abs_tol: float = 0.0) -> dict:
    """Check declared metric pairs; tolerances apply after canonical conversion.

    Registry is caller-declared, never extracted from reports or magnitudes.
    Empty batches and unresolved evidence cannot yield overall PASS.
    """
    for tolerance in (rel_tol, abs_tol):
        if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or not math.isfinite(tolerance) or tolerance < 0:
            raise ValueError("Tolerances must be finite nonnegative numbers")
    if not isinstance(document, Mapping):
        raise ValueError("Document must be an object")
    metrics = document.get("metrics")
    pairs = document.get("comparisons")
    dimensions = {dimension for dimension, _ in UNITS.values()}
    if not isinstance(metrics, Mapping) or any(
        not isinstance(key, str) or not key.strip() or not isinstance(value, str)
        or value not in dimensions for key, value in metrics.items()
    ):
        raise ValueError("metrics must map explicit metric identities to supported dimensions")
    if not isinstance(pairs, list):
        raise ValueError("comparisons must be a list")
    outcomes = []
    for index, pair in enumerate(pairs):
        if not isinstance(pair, Mapping):
            outcomes.append({"index": index, "status": "FAIL", "reason": "invalid_pair"})
            continue
        left = _measurement(pair.get("left"), metrics)
        right = _measurement(pair.get("right"), metrics)
        if "FAIL" in (left[0], right[0]):
            status, reason = "FAIL", ";".join(x[1] for x in (left, right) if x[0] == "FAIL")
        elif "unresolved" in (left[0], right[0]):
            status, reason = "unresolved", ";".join(x[1] for x in (left, right) if x[0] == "unresolved")
        elif left[3] != right[3]:
            status, reason = "FAIL", "metric_identity_mismatch"
        else:
            equal = math.isclose(left[2], right[2], rel_tol=rel_tol, abs_tol=abs_tol)
            status, reason = ("PASS", "equivalent") if equal else ("FAIL", "value_mismatch")
        outcomes.append({"index": index, "status": status, "reason": reason,
                         "left_canonical": left[2], "right_canonical": right[2]})
    counts = Counter(row["status"] for row in outcomes)
    overall = "FAIL" if counts["FAIL"] else (
        "unresolved" if counts["unresolved"] or not outcomes else "PASS")
    return {"overall_status": overall, "counts": {
        key: counts[key] for key in ("PASS", "FAIL", "unresolved")
    }, "outcomes": outcomes}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args(argv)
    try:
        result = check_metric_units(json.loads(args.input.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        print(json.dumps({"overall_status": "FAIL", "error": str(exc)}))
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
