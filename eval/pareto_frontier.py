"""Offline accuracy/cost frontier for normalized, same-scope router tables."""
from __future__ import annotations

import pandas as pd

from eval.router_comparison import assemble_router_comparison


def mark_pareto_frontier(table: pd.DataFrame) -> pd.DataFrame:
    """Copy a normalized comparison table and annotate exact Pareto dominance.

    Point IDs are (router_alias, threshold) tuples. Witnesses contain *all*
    dominating IDs in sorted order, independent of input order. Only strict
    ``accuracy`` and ``cost_usd`` are objectives; no fallback or interpolation
    is performed. Missing objectives remain unavailable, not dominated.

    Scope hashes and cost_basis are declarations, not verified provenance.
    Runtime is quadratic in the number of available operating points.
    """
    if not isinstance(table, pd.DataFrame) or table.empty:
        raise ValueError("A nonempty normalized comparison DataFrame is required")
    required = {"router_alias", "threshold", "split", "scope_rows",
                "ordered_scope_ids_sha256", "cost_basis"}
    if not table.columns.is_unique or not required <= set(table.columns):
        raise ValueError("Missing or duplicate normalized table columns")
    output_columns = {"point_id", "pareto_status", "dominance_witnesses",
                      "pareto_unavailable_reason"}
    if output_columns & set(table.columns):
        raise ValueError("Pareto output columns must not already exist")
    aliases = table["router_alias"].tolist()
    if any(not isinstance(x, str) or not x.strip() for x in aliases):
        raise ValueError("Router aliases must be nonempty strings")
    bases = table["cost_basis"].tolist()
    if any(not isinstance(x, str) or not x.strip() or x == "unknown" for x in bases):
        raise ValueError("Explicit known cost_basis is required on every point")
    # Reuse the normalized table's existing numeric/scope/coverage contract.
    # This also rejects duplicate router/threshold IDs, including unavailable rows.
    unique_aliases = list(dict.fromkeys(aliases))
    normalized = assemble_router_comparison(
        {alias: table.loc[table.router_alias == alias] for alias in unique_aliases},
        expected_routers=unique_aliases,
    )["table"]
    points = {}
    for row in normalized.to_dict("records"):
        key = (row["router_alias"], row["threshold"])
        missing = [name for name in ("accuracy", "cost_usd") if pd.isna(row[name])]
        points[key] = (row["accuracy"], row["cost_usd"], missing)
    labels, witnesses, reasons, ids = [], [], [], []
    for alias, threshold in zip(aliases, table["threshold"]):
        key = (alias, threshold)
        accuracy, cost, missing = points[key]
        dominant = tuple(sorted(
            other for other, (other_acc, other_cost, other_missing) in points.items()
            if not missing and not other_missing
            and other_acc >= accuracy and other_cost <= cost
            and (other_acc > accuracy or other_cost < cost)
        ))
        ids.append(key)
        labels.append("unavailable" if missing else "dominated" if dominant else "frontier")
        witnesses.append(dominant)
        reasons.append("missing strict metric(s): " + ", ".join(missing) if missing else None)
    result = table.copy(deep=True)
    result["point_id"] = ids
    result["pareto_status"] = labels
    result["dominance_witnesses"] = witnesses
    result["pareto_unavailable_reason"] = reasons
    return result
