"""Assemble offline simulator operating points; never select a router/threshold."""
from __future__ import annotations

from collections.abc import Mapping
import math
from numbers import Real
import re

import numpy as np
import pandas as pd

from src.routers.base import validate_threshold


LATENCY_PREFIXES = ("model_latency", "router_overhead", "replay_plus_router")
METRICS = ("accuracy", "accuracy_observed", "cost_usd", "known_cost_subtotal_usd",
           "billed_cost_usd") + tuple(
    f"{prefix}_{stat}{observed}_s" for prefix in LATENCY_PREFIXES
    for stat in ("mean", "p50", "p95") for observed in ("", "_observed"))
COUNTS = ("correct", "cost") + LATENCY_PREFIXES


def _missing(value):
    return value is None or value is pd.NA or (
        isinstance(value, Real) and math.isnan(value))


def _number(value, field, *, integer=False, upper=None):
    if (isinstance(value, (bool, np.bool_)) or not isinstance(value, Real)
            or not math.isfinite(value) or value < 0
            or (integer and int(value) != value)
            or (upper is not None and value > upper)):
        raise ValueError(f"Invalid nonnegative finite telemetry: {field}")
    return int(value) if integer else float(value)


def _aliases(values):
    if isinstance(values, (str, bytes)):
        raise ValueError("Router aliases must be an explicit nonempty sequence")
    result = list(values)
    if not result or any(not isinstance(x, str) or not x.strip() for x in result):
        raise ValueError("Router aliases must be nonempty strings")
    if len(set(result)) != len(result):
        raise ValueError("Duplicate router alias")
    return result


def assemble_router_comparison(summaries, *, expected_routers):
    """Return table, coverage and unavailable_metrics (no aggregation/selection).

    ``summaries`` maps explicit aliases to simulator DataFrames/record lists.
    Missing expected routers and unequal threshold grids are reported, not
    intersected away. Every supplied row must have identical ordered ID scope.
    Input hashes are declarations: this function cannot attest the underlying IDs.
    Missing telemetry stays null, including its coverage when counts are absent.
    Duplicate column labels are rejected, including in empty summaries.
    """
    expected = _aliases(expected_routers)
    if not isinstance(summaries, Mapping) or not summaries:
        raise ValueError("Nonempty mapping of explicit router aliases is required")
    supplied = _aliases(summaries.keys())
    if set(supplied) - set(expected):
        raise ValueError("Unexpected router aliases; declare all expected routers")
    records, keys, scopes = [], set(), set()
    semantics = {name: set() for name in (
        "cost_basis", "model_latency_scope", "router_overhead_scope", "latency_interpretation")}
    for alias, summary in summaries.items():
        frame = pd.DataFrame(summary).copy(deep=True)
        if not frame.columns.is_unique:
            duplicates = frame.columns[frame.columns.duplicated()].tolist()
            raise ValueError(f"Duplicate summary columns for router {alias!r}: {duplicates!r}")
        if frame.empty:
            continue
        for row in frame.to_dict("records"):
            if not {"threshold", "split", "scope_rows", "ordered_scope_ids_sha256"} <= row.keys():
                raise ValueError("Missing threshold/split/scope identity")
            threshold = validate_threshold(row["threshold"])
            key = (alias, threshold)
            if key in keys:
                raise ValueError("Duplicate router/threshold key")
            keys.add(key)
            split, digest = row["split"], row["ordered_scope_ids_sha256"]
            n = _number(row["scope_rows"], "scope_rows", integer=True)
            if (not n or split not in ("train", "val", "test") or not isinstance(digest, str)
                    or re.fullmatch(r"[0-9a-f]{64}", digest) is None):
                raise ValueError("Invalid split/scope identity")
            scopes.add((split, n, digest))
            if len(scopes) != 1:
                raise ValueError("Cannot compare different split/scope_rows/ordered_scope_ids_sha256")
            row.update(router_alias=alias, threshold=threshold, scope_rows=n)
            reasons = {}
            for name in semantics:
                value = row.get(name)
                if not _missing(value):
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError(f"Invalid metric semantics: {name}")
                    semantics[name].add(value)
                    if len(semantics[name]) > 1:
                        raise ValueError(f"Incompatible metric semantics: {name}")
            for field in METRICS:
                value = row.get(field)
                if _missing(value):
                    row[field] = None
                    reasons[field] = "not supplied or unknown in simulator summary"
                else:
                    row[field] = _number(value, field, upper=1 if field.startswith("accuracy") else None)
            # Also reject malformed numeric simulator telemetry not used as metrics.
            for field, value in list(row.items()):
                if field.endswith(("_calls", "_share")) and not _missing(value):
                    row[field] = _number(value, field, integer=field.endswith("_calls"),
                                         upper=1 if field.endswith("_share") else n)
            for prefix in COUNTS:
                observed, missing = prefix + "_observed", prefix + "_missing"
                for field in (observed, missing):
                    value = row.get(field)
                    row[field] = None if _missing(value) else _number(value, field, integer=True, upper=n)
                obs, miss = row[observed], row[missing]
                if obs is not None and miss is not None and obs + miss != n:
                    raise ValueError(f"Inconsistent coverage counts: {prefix}")
                row[prefix + "_coverage"] = None if obs is None else obs / n
                strict = ({"correct": ("accuracy",), "cost": ("cost_usd",)}.get(prefix)
                          or tuple(f"{prefix}_{s}_s" for s in ("mean", "p50", "p95")))
                if (obs is not None and obs < n) or (miss is not None and miss > 0):
                    if any(row[field] is not None for field in strict):
                        raise ValueError(f"Strict metric with incomplete coverage: {prefix}")
                observed_metrics = (
                    ("accuracy_observed",) if prefix == "correct" else
                    tuple(f"{prefix}_{s}_observed_s" for s in ("mean", "p50", "p95"))
                    if prefix in LATENCY_PREFIXES else ())
                if obs == 0 or miss == n:
                    if any(row[field] is not None for field in observed_metrics):
                        raise ValueError(f"Observed metric without observations: {prefix}")
                    for field in observed_metrics:
                        reasons[field] = "no observations in simulator summary"
            row["metric_unavailable_reasons"] = reasons
            records.append(row)
    if not records:
        raise ValueError("At least one simulator operating point is required")
    table = pd.DataFrame(records)
    thresholds = sorted({key[1] for key in keys})
    coverage = pd.DataFrame([
        {"router_alias": alias, "threshold": threshold, "present": (alias, threshold) in keys}
        for alias in expected for threshold in thresholds])
    return {"table": table, "coverage": coverage,
            "missing_routers": [alias for alias in expected if not any(k[0] == alias for k in keys)],
            "unavailable_metrics": {
                "AUC": "not computed: operating-point summaries lack validated curve inputs",
                "APGR": "not computed: no validated definition/baselines supplied",
                "CPT": "not computed: no validated definition/inputs supplied"}}
