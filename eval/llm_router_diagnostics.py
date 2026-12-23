"""Pure offline summaries of request-local LLMRouter observations (no clients)."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
import math
from numbers import Integral, Real

import numpy as np
import pandas as pd


GROUP_KEYS = ("source", "split", "router_tier")
MEASUREMENTS = ("cost_usd", "latency_s", "input_tokens", "output_tokens", "thinking_tokens")
COUNTS = ("valid_rating", "parse_error", "client_error", "fallback")
LIMITATION = (
    "Offline observation diagnostics, not rating correctness or validation results. "
    "Router overhead only; excludes solver calls. Metadata is not verified billing "
    "or measured network latency. Compare only identical ID scopes and configurations."
)


def _measurement(value, field):
    if value is None:
        return None
    integer = field.endswith("tokens")
    if (isinstance(value, (bool, np.bool_))
            or not isinstance(value, Integral if integer else Real)
            or value < 0):
        raise ValueError(f"Invalid nonnegative finite measurement: {field}")
    # Counts have no float-range limit; even the finiteness check would coerce
    # a Python int to float and can overflow or lose precision.
    if integer:
        return int(value)
    try:
        measurement = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"Invalid nonnegative finite measurement: {field}") from exc
    if not math.isfinite(measurement):
        raise ValueError(f"Invalid nonnegative finite measurement: {field}")
    return measurement


def summarize_llm_router_observations(records) -> pd.DataFrame:
    """Group joined records by source/split/router_tier, without routing again.

    Each mapping has string id/source/split, chosen_tier (integer 0/1/2), and
    observation (the mapping returned by route_with_telemetry). IDs are unique
    within each group; the same ID may appear for local and flash comparisons.
    Supply ONE run/threshold per call. Missing numeric metadata is None or an
    absent key; malformed supplied values (including NaN) are rejected, not hidden.
    Inconsistent rating/error/fallback observations are rejected. No raw error
    text, reason, prompt, question or gold is included in the output.
    """
    groups = defaultdict(list)
    seen = set()
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError("Each record must be a mapping")
        for key in ("id", "source", "split"):
            if not isinstance(record.get(key), str) or not record[key].strip():
                raise ValueError(f"{key} must be a nonempty string")
        observation = record.get("observation")
        if not isinstance(observation, Mapping):
            raise ValueError("observation must be a mapping")
        router_tier = observation.get("router_tier")
        if router_tier not in ("local", "flash", "pro"):
            raise ValueError("Invalid router_tier")
        scope = (record["source"], record["split"], router_tier)
        identity = (*scope, record["id"])
        if identity in seen:
            raise ValueError("Duplicate ID within source/split/router_tier scope")
        seen.add(identity)
        chosen = record.get("chosen_tier")
        if isinstance(chosen, (bool, np.bool_)) or not isinstance(chosen, Integral) or chosen not in (0, 1, 2):
            raise ValueError("chosen_tier must be integer 0, 1 or 2")
        if not {"difficulty", "parse_error", "error"} <= observation.keys():
            raise ValueError("Missing rating/error observation fields")
        difficulty, parse_error, error = (observation[k] for k in ("difficulty", "parse_error", "error"))
        if type(parse_error) is not bool:
            raise ValueError("parse_error must be boolean")
        if error is not None and (not isinstance(error, str) or not error.strip()):
            raise ValueError("error must be None or a nonempty string")
        client_error = error is not None
        valid = type(difficulty) is int and 1 <= difficulty <= 5
        if ((difficulty is not None and not valid) or sum((valid, parse_error, client_error)) != 1):
            raise ValueError("Inconsistent rating/parse/client error observation")
        failed = parse_error or client_error
        if failed and chosen != 2:
            raise ValueError("Error observation must select Pro fallback")
        groups[scope].append({
            "valid_rating": valid, "parse_error": parse_error,
            "client_error": client_error, "fallback": failed and chosen == 2,
            **{key: _measurement(observation.get(key), key) for key in MEASUREMENTS},
        })

    columns = [*GROUP_KEYS, "n_total"]
    columns += [field for name in COUNTS for field in (f"n_{name}", f"{name}_denominator", f"{name}_rate")]
    for field in MEASUREMENTS:
        columns += [f"{field}_known_count", f"{field}_unknown_count", f"{field}_coverage"]
        columns += (["latency_s_p50", "latency_s_p95"] if field == "latency_s"
                    else [f"{field}_known_subtotal", f"{field}_strict_total"])
    rows = []
    for scope, entries in sorted(groups.items()):
        n = len(entries)
        row = dict(zip(GROUP_KEYS, scope))
        row["n_total"] = n
        for name in COUNTS:
            count = sum(entry[name] for entry in entries)
            row.update({f"n_{name}": count, f"{name}_denominator": n, f"{name}_rate": count / n})
        for field in MEASUREMENTS:
            known = [entry[field] for entry in entries if entry[field] is not None]
            count = len(known)
            row.update({f"{field}_known_count": count, f"{field}_unknown_count": n - count,
                        f"{field}_coverage": count / n})
            if field == "latency_s":
                row.update({f"latency_s_p{q}": float(np.percentile(known, q)) if known else None
                            for q in (50, 95)})
            else:
                subtotal = sum(known) if known else None
                if field == "cost_usd" and subtotal is not None and not math.isfinite(subtotal):
                    raise ValueError(f"Non-finite aggregate: {field}")
                row.update({f"{field}_known_subtotal": subtotal,
                            f"{field}_strict_total": subtotal if count == n else None})
        rows.append(row)
    # Object dtype keeps unknown strict totals as None instead of coercing to NaN.
    table = pd.DataFrame(rows, columns=columns, dtype=object)
    table.attrs["limitation"] = LIMITATION
    return table
