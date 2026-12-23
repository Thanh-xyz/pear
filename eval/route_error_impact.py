"""Offline observed outcomes, not a causal estimate of routing damage.

Routing labels are never used to infer correctness. Boolean observations only;
missing responses, numeric flags and strings are unknown, not model failures.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

from eval.error_analysis import (
    LABELS, _source_bucket, _valid_code, classify_route_error,
    summarize_route_errors,
)

_TIERS = ("local", "flash", "pro")
_ROUTES = ("exact", "under_route", "over_route", "unsolvable_label3")
_OUTCOMES = ("correct", "wrong", "unknown")


def _outcome(value: Any) -> str:
    if isinstance(value, (bool, np.bool_)):
        return "correct" if value else "wrong"
    return "unknown"


def summarize_route_error_impact(
    rows: Sequence[Mapping[str, Any]] | pd.DataFrame, *,
    pred_col: str = "predicted_tier", label_col: str = "label",
    source_col: str = "source",
) -> dict[str, Any]:
    """Return overall and source/label/source×label tables, without mutation.

    Codes follow error_analysis exactly (numeric 0–2 predictions, 0–3
    labels; string codes excluded). Label 3 is separate, never under-route.
    Outcome rates/coverage use the corresponding route count, including
    unknown outcomes. Confirmed non-monotonic under-routes additionally need
    chosen=True and label-tier=False; correct under-routes alone do not prove
    that pattern. Observed wrong does not prove escalation would fix it.

    Costs are inherited unchanged from summarize_route_errors: nonnegative
    per-row waste and signed delta, partial known subtotals, null complete
    totals when prices are missing. No cost is inferred from correctness.
    Counts represent input rows, not deduplicated cases or human reviews.
    """
    records = rows.to_dict(orient="records") if isinstance(rows, pd.DataFrame) else list(rows)

    def summarize(group: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        result = summarize_route_errors(
            group, pred_col=pred_col, label_col=label_col, source_col=source_col,
        )["overall"]
        counts = {f"{route}_{outcome}": 0 for route in _ROUTES for outcome in _OUTCOMES}
        confirmed = comparison_known = 0
        for row in group:
            route = classify_route_error(row.get(pred_col), row.get(label_col))
            if route == "unknown_excluded":
                continue
            chosen = _outcome(row.get(f"correct_{_TIERS[int(row[pred_col])]}"))
            counts[f"{route}_{chosen}"] += 1
            if route == "under_route" and chosen == "correct":
                reference = _outcome(row.get(f"correct_{_TIERS[int(row[label_col])]}"))
                comparison_known += reference != "unknown"
                confirmed += reference == "wrong"
        result.update(counts)
        for route in _ROUTES:
            denominator = result[route]
            known = denominator - counts[f"{route}_unknown"]
            result[f"{route}_correctness_known_count"] = known
            result[f"{route}_correctness_coverage"] = known / denominator if denominator else None
            for outcome in _OUTCOMES:
                result[f"{route}_{outcome}_rate"] = counts[f"{route}_{outcome}"] / denominator if denominator else None
        result["under_route_nonmonotonic_confirmed"] = confirmed
        result["under_route_correct_reference_known_count"] = comparison_known
        correct = counts["under_route_correct"]
        result["under_route_correct_reference_coverage"] = comparison_known / correct if correct else None
        result["under_route_nonmonotonic_rate_among_reference_known"] = confirmed / comparison_known if comparison_known else None
        known_costs = result["over_route"] - result["unknown_wasted_cost_count"]
        result["over_route_cost_known_count"] = known_costs
        result["over_route_cost_coverage"] = known_costs / result["over_route"] if result["over_route"] else None
        return result

    overall = summarize(records)

    def table(keys: tuple[str, ...]) -> pd.DataFrame:
        groups: dict[tuple[Any, ...], list[Mapping[str, Any]]] = defaultdict(list)
        for row in records:
            label = row.get(label_col)
            buckets = {"source": _source_bucket(row.get(source_col)),
                       "label": int(label) if _valid_code(label, LABELS) else "<unknown>"}
            groups[tuple(buckets[key] for key in keys)].append(row)
        output = []
        for values, group in groups.items():
            identity = dict(zip(keys, values))
            if "source" in identity:
                # Keep the tagged key for grouping, but expose the source name
                # separately, just like error_analysis._summaries does.
                missing, source = identity["source"]
                identity.update(source=source, source_is_missing=missing)
            output.append({**identity, **summarize(group)})
        columns = [*keys, *(["source_is_missing"] if "source" in keys else []), *overall]
        return pd.DataFrame(output, columns=columns, dtype=object)

    return {"overall": overall, "by_source": table(("source",)),
            "by_label": table(("label",)), "by_source_label": table(("source", "label"))}
