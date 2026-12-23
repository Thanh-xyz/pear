"""Sharp marginal routing-count bounds; never select or update a reference label."""
from __future__ import annotations

from collections.abc import Mapping, Sequence, Set
from typing import Any

import pandas as pd

from eval.error_analysis import LABELS, TIERS, _valid_code, classify_route_error

ROUTES = ("exact", "under_route", "over_route", "unsolvable_label3")
WARNING = (
    "Bounds are sharp separately under independent per-ID label choices. "
    "Cell bounds need not be jointly attainable in one confusion matrix; "
    "they are not two realizable gold configurations. No gold is selected."
)


def routing_label_bounds(
    rows: Sequence[Mapping[str, Any]] | pd.DataFrame,
) -> dict[str, Any]:
    """Analyze rows with unique string id, predicted_tier and acceptable_labels.

    Labels/predictions follow error_analysis's numeric-code validation (including
    integral-valued floats, excluding booleans and strings). Missing values are
    rejected, not imputed to label 3. Label 3 is unsolvable_label3, never under.
    Repeated entries within a label collection have set semantics. Empty input
    is valid, with zero counts and null rates. No input is modified.

    For each additive statistic, sum per-ID minima/maxima. Independent choices
    attain each endpoint, without enumerating assignments. This assumes the
    Cartesian product of label sets: coupled adjudication constraints are NOT
    modeled. Rates use the fixed all-valid-ID denominator, including label 3;
    no conditional-solvable rate is inferred by dividing unrelated endpoints.
    """
    records = rows.to_dict(orient="records") if isinstance(rows, pd.DataFrame) else list(rows)
    validated = []
    seen: set[str] = set()
    for row in records:
        if not isinstance(row, Mapping):
            raise ValueError("Each row must be a mapping")
        identifier = row.get("id")
        if not isinstance(identifier, str) or not identifier.strip() or identifier in seen:
            raise ValueError("id must be a nonempty unique string")
        seen.add(identifier)
        pred = row.get("predicted_tier")
        if not _valid_code(pred, TIERS):
            raise ValueError(f"Invalid predicted_tier for {identifier!r}")
        labels = row.get("acceptable_labels")
        if (not isinstance(labels, (Sequence, Set)) or isinstance(labels, (str, bytes))
                or not labels):
            raise ValueError(f"Nonempty acceptable_labels collection required for {identifier!r}")
        if any(not _valid_code(label, LABELS) for label in labels):
            raise ValueError(f"Invalid acceptable_labels for {identifier!r}")
        validated.append((identifier, int(pred), sorted({int(label) for label in labels})))

    def bounds(contributions: list[list[int]]) -> dict[str, int]:
        return {"min": sum(min(values) for values in contributions),
                "max": sum(max(values) for values in contributions)}

    possible = [
        [classify_route_error(pred, label) for label in labels]
        for _, pred, labels in validated
    ]
    counts = {route: bounds([[int(value == route) for value in options] for options in possible])
              for route in ROUTES}
    n = len(validated)
    return {
        "n_total": n,
        "n_valid": n,
        "n_excluded_unknown": 0,
        "n_ambiguous_labels": sum(len(labels) > 1 for _, _, labels in validated),
        "count_bounds": counts,
        "denominators": {
            "all_valid_pairs": n,
            "solvable_pairs": bounds([[int(label != 3) for label in labels]
                                      for _, _, labels in validated]),
        },
        "rate_bounds_all_valid_pairs": {
            route: {endpoint: value / n if n else None for endpoint, value in limits.items()}
            for route, limits in counts.items()
        },
        "under_minus_over_count_bounds": bounds([
            [int(value == "under_route") - int(value == "over_route") for value in options]
            for options in possible
        ]),
        "confusion_bounds": {
            "row_axis": "predicted_tier", "column_axis": "true_label",
            "predicted_tiers": list(TIERS), "true_labels": list(LABELS),
            "cells": [
                {"predicted_tier": pred, "true_label": label,
                 **bounds([[int(p == pred and choice == label) for choice in labels]
                           for _, p, labels in validated])}
                for pred in TIERS for label in LABELS
            ],
            "jointly_attainable_not_guaranteed": True,
        },
        "per_id": [
            {"id": identifier, "predicted_tier": pred, "acceptable_labels": labels,
             "possible_routes": sorted(set(options)),
             "certain_route": options[0] if len(set(options)) == 1 else None}
            for (identifier, pred, labels), options in zip(validated, possible)
        ],
        "warning": WARNING,
    }
