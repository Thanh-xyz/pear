"""Synthetic sampling diagnostics, not human review or population estimates.

Run: .venv/bin/python -m examples.error_sampling_stability_offline --out DIR
"""
from __future__ import annotations

import argparse
from itertools import combinations
from pathlib import Path

import pandas as pd

from eval.error_analysis import (
    classify_route_error,
    sample_error_cases,
    sample_error_cases_by_source,
)

# Locked before running the experiment; never rank or select seeds by coverage.
SEEDS = (7, 19, 42, 101, 2026)
ROUTES = ("under_route", "over_route")
SAMPLERS = ("ordinary", "source_stratified")


def synthetic_rows() -> list[dict]:
    """Skewed sources, missing metadata, literal sentinel, and ineligible group."""
    rows = []
    for source, under, over in (
        ("major", 240, 180), ("rare", 1, 2), (None, 2, 1),
        ("<missing>", 1, 1), ("under_only", 1, 0),
    ):
        for route, count, pred, label in (
            ("under_route", under, 0, 2), ("over_route", over, 2, 0),
        ):
            for _ in range(count):
                rows.append({"id": f"synthetic-{len(rows):04d}", "source": source,
                             "predicted_tier": pred, "label": label,
                             "question": f"Synthetic {route}; no mathematical review",
                             "review_status": "not_reviewed"})
    for pred, label in ((1, 1), (0, 3), (None, 2)):
        rows.append({"id": f"synthetic-{len(rows):04d}", "source": "no_errors",
                     "predicted_tier": pred, "label": label,
                     "review_status": "not_reviewed"})
    return rows


def source_key(row: dict) -> tuple[bool, str]:
    """Keep missing metadata distinct from the literal string '<missing>'."""
    value = row.get("source")
    missing = bool(pd.isna(value))
    return missing, "" if missing else value


def jaccard(left: set[str], right: set[str]) -> float | None:
    """An empty union has undefined overlap, not perfect agreement."""
    union = left | right
    return len(left & right) / len(union) if union else None


def compare_sampling(rows: list[dict] | None = None, *, n_under: int = 30,
                     n_over: int = 20) -> dict[str, pd.DataFrame]:
    """Call both existing samplers with equal budgets on every locked seed.

    Coverage denominators are route-specific sources with >=1 eligible row.
    Tables retain zero-capacity sources, but exclude them from denominators.
    """
    rows = synthetic_rows() if rows is None else rows
    # Let the established source sampler validate identities, sources and budgets.
    validated = sample_error_cases_by_source(
        rows, n_under=n_under, n_over=n_over, seed=SEEDS[0])
    groups = list(dict.fromkeys(source_key(row) for row in rows))
    pools = {route: [row for row in rows if classify_route_error(
        row.get("predicted_tier"), row.get("label")) == route] for route in ROUTES}
    summaries, sources, selections, overlaps = [], [], [], []
    ids_by_run = {}
    for seed in SEEDS:
        ordinary = sample_error_cases(rows, n_under=n_under, n_over=n_over, seed=seed)
        balanced = validated if seed == SEEDS[0] else sample_error_cases_by_source(
            rows, n_under=n_under, n_over=n_over, seed=seed)
        for sampler, samples in zip(SAMPLERS, (ordinary, balanced["samples"])):
            for route, requested in zip(ROUTES, (n_under, n_over)):
                cases = samples[route]
                eligible = {source_key(row) for row in pools[route]}
                covered = {source_key(row) for row in cases}
                denominator = len(eligible)
                missing_groups = len(eligible - covered)
                summaries.append({
                    "sampler": sampler, "seed": seed, "route": route,
                    "requested": requested, "available": len(pools[route]),
                    "selected": len(cases), "shortfall": requested - len(cases),
                    "eligible_sources": denominator, "covered_sources": len(covered),
                    "missing_groups": missing_groups,
                    "source_coverage": len(covered) / denominator if denominator else None,
                    "missing_group_rate": missing_groups / denominator if denominator else None,
                })
                for missing, source in groups:
                    key = (missing, source)
                    available = sum(source_key(row) == key for row in pools[route])
                    selected = sum(source_key(row) == key for row in cases)
                    sources.append({"sampler": sampler, "seed": seed, "route": route,
                                    "source": None if missing else source,
                                    "source_missing": missing, "available": available,
                                    "selected": selected, "eligible": available > 0,
                                    "group_omitted": available > 0 and selected == 0})
                ids_by_run[sampler, seed, route] = {row["id"] for row in cases}
                selections.extend({"sampler": sampler, "seed": seed, "route": route,
                                   "id": row["id"], "source": row.get("source"),
                                   "source_missing": source_key(row)[0],
                                   "review_status": row["review_status"]} for row in cases)
    for sampler in SAMPLERS:
        for route in ROUTES:
            for left_seed, right_seed in combinations(SEEDS, 2):
                left = ids_by_run[sampler, left_seed, route]
                right = ids_by_run[sampler, right_seed, route]
                overlaps.append({"sampler": sampler, "route": route,
                                 "left_seed": left_seed, "right_seed": right_seed,
                                 "intersection": len(left & right), "union": len(left | right),
                                 "jaccard": jaccard(left, right)})
    return {"summary": pd.DataFrame(summaries),
            "by_source": pd.DataFrame(sources, columns=[
                "sampler", "seed", "route", "source", "source_missing", "available",
                "selected", "eligible", "group_omitted"]),
            "selections": pd.DataFrame(selections, columns=[
                "sampler", "seed", "route", "id", "source", "source_missing", "review_status"]),
            "overlap": pd.DataFrame(overlaps)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    # Refuse to replace an existing output directory, including real packets.
    args.out.mkdir(parents=True, exist_ok=False)
    tables = compare_sampling()
    for name, table in tables.items():
        table.to_json(args.out / f"{name}.json", orient="records", indent=2)
    print(tables["summary"].to_string(index=False))
    print("Synthetic only; all selections not_reviewed. No population-quality inference.")


if __name__ == "__main__":
    main()
