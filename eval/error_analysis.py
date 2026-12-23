"""Offline router diagnostics over saved predictions and reviewed observations."""
from __future__ import annotations

import math
from collections import defaultdict
from numbers import Integral, Real
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

TIERS = (0, 1, 2)
LABELS = (0, 1, 2, 3)
MISSING_SOURCE = "<missing>"
_COST_COLUMNS = ("cost_local", "cost_flash", "cost_pro")
_ROUTES = ("exact", "under_route", "over_route", "unsolvable_label3")
_PAIRS = (("local", "pro"), ("local", "flash"), ("flash", "pro"))
_REQUIRED_BY_SOURCE_COLUMNS = ("source", "under_route_rate", "over_route_rate")


def _valid_code(value: Any, allowed: tuple[int, ...]) -> bool:
    return isinstance(value, Real) and not isinstance(value, (bool, np.bool_)) and value in allowed


def routing_confusion_matrix(
    rows: Sequence[Mapping[str, Any]], *, pred_col: str = "predicted_tier", label_col: str = "label"
) -> dict[str, Any]:
    """Count valid pairs on fixed axes, including label 3 even when absent."""
    counts = np.zeros((len(TIERS), len(LABELS)), dtype=int)
    for row in rows:
        predicted, label = row.get(pred_col), row.get(label_col)
        if _valid_code(predicted, TIERS) and _valid_code(label, LABELS):
            counts[int(predicted), int(label)] += 1
    valid = int(counts.sum())
    matrix = pd.DataFrame(counts, index=TIERS, columns=LABELS).rename_axis(
        index="predicted_tier", columns="true_label"
    )
    return {"n_total": len(rows), "n_valid": valid, "n_excluded_unknown": len(rows) - valid,
            "matrix": matrix}


def classify_route_error(predicted_tier: int, true_label: int) -> str:
    """Classify a pair, excluding missing, non-integral and out-of-domain codes."""
    if not _valid_code(predicted_tier, TIERS) or not _valid_code(true_label, LABELS):
        return "unknown_excluded"
    if true_label == 3:
        return "unsolvable_label3"
    if predicted_tier == true_label:
        return "exact"
    return "under_route" if predicted_tier < true_label else "over_route"


def _is_missing_scalar(value: Any) -> bool:
    if value is None:
        return True
    try:
        result = pd.isna(value)
    except (TypeError, ValueError):
        return False
    return bool(result) if isinstance(result, (bool, np.bool_)) else False


def _source_bucket(value: Any) -> tuple[bool, Any]:
    """Use tagged identity, never a display sentinel alone, as the group key."""
    missing = _is_missing_scalar(value)
    return missing, MISSING_SOURCE if missing else value


def _summaries(
    rows: Sequence[Mapping[str, Any]],
    source_col: str,
    summarize: Callable[[Sequence[Mapping[str, Any]]], dict[str, Any]],
) -> dict[str, Any]:
    groups = defaultdict(list)
    for row in rows:
        groups[_source_bucket(row.get(source_col))].append(row)
    overall = summarize(rows)
    by_source = pd.DataFrame(
        [{"source": source, "source_is_missing": missing, **summarize(group)}
         for (missing, source), group in groups.items()],
        columns=["source", "source_is_missing", *overall], dtype=object,
    )
    return {"overall": overall, "by_source": by_source}


def _known_cost(value: Any) -> bool:
    if not isinstance(value, Real) or isinstance(value, (bool, np.bool_)):
        return False
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return False
    return math.isfinite(numeric) and numeric >= 0.0


def _safe_fsum(values: Sequence[float]) -> float | None:
    if not values:
        return None
    try:
        total = math.fsum(values)
    except OverflowError:
        return None
    return total if math.isfinite(total) else None


def summarize_route_errors(
    rows: Sequence[Mapping[str, Any]], *, pred_col: str = "predicted_tier",
    label_col: str = "label", source_col: str = "source",
) -> dict[str, Any]:
    """Report counts and fractions overall and by source.

    Route rates use all valid pairs, including label 3. Exclusion rates use all
    rows. Cost deltas require observed costs for both compared tiers. Wasted
    cost clamps each over-route delta at ``max(0.0, chosen - needed)`` so
    cheaper-tier anomalies cannot cancel positive waste; signed deltas are
    reported separately via ``*_net_cost_delta_usd``. An empty or overflowing
    set of observed deltas has no known subtotal.
    """
    def summarize(group: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        counts = dict.fromkeys((*_ROUTES, "unknown_excluded"), 0)
        wasted_deltas: list[float] = []
        signed_deltas: list[float] = []
        for row in group:
            predicted, label = row.get(pred_col), row.get(label_col)
            route = classify_route_error(predicted, label)
            counts[route] += 1
            if route == "over_route":
                chosen = row.get(_COST_COLUMNS[int(predicted)])
                needed = row.get(_COST_COLUMNS[int(label)])
                if _known_cost(chosen) and _known_cost(needed):
                    delta = float(chosen) - float(needed)
                    if math.isfinite(delta):
                        signed_deltas.append(delta)
                        wasted_deltas.append(max(0.0, delta))

        total = len(group)
        valid = total - counts["unknown_excluded"]
        unknown_costs = counts["over_route"] - len(wasted_deltas)
        known_cost = _safe_fsum(wasted_deltas)
        known_signed_delta = _safe_fsum(signed_deltas)
        return {
            "n_total": total, "n_valid": valid, **counts,
            **{f"{route}_rate": counts[route] / valid if valid else None for route in _ROUTES},
            "unknown_excluded_rate": counts["unknown_excluded"] / total if total else None,
            "over_route_wasted_cost_usd": None if unknown_costs else known_cost,
            "known_wasted_cost_usd": known_cost,
            "over_route_net_cost_delta_usd": None if unknown_costs else known_signed_delta,
            "known_net_cost_delta_usd": known_signed_delta,
            "unknown_wasted_cost_count": unknown_costs,
        }

    return _summaries(rows, source_col, summarize)


def sample_error_cases(
    rows: Sequence[Mapping[str, Any]], *, n_under: int = 30, n_over: int = 20,
    seed: int = 42, pred_col: str = "predicted_tier", label_col: str = "label",
) -> dict[str, list[dict[str, Any]]]:
    """Sample eligible rows without replacement and reset review status on copies.

    ``seed`` must be a nonnegative Integral, excluding Python/NumPy booleans.
    Validate it before reading rows and normalize it to a Python int for NumPy;
    arbitrarily large nonnegative integers are supported (no uint32 cap).
    """
    limits = {"under_route": n_under, "over_route": n_over}
    if any(isinstance(limit, bool) or not isinstance(limit, Integral) or limit < 0
           for limit in limits.values()):
        raise ValueError("Sample sizes must be nonnegative integers")
    if isinstance(seed, (bool, np.bool_)) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    seed = int(seed)
    pools = {route: [] for route in limits}
    for row in rows:
        route = classify_route_error(row.get(pred_col), row.get(label_col))
        if route in pools:
            pools[route].append(row)

    rng = np.random.default_rng(seed)
    samples = {}
    for route, pool in pools.items():
        indices = rng.choice(len(pool), size=min(limits[route], len(pool)), replace=False)
        samples[route] = [dict(pool[index], review_status="not_reviewed") for index in indices]
    return samples


def sample_error_cases_by_source(
    rows: Sequence[Mapping[str, Any]], *, n_under: int = 30, n_over: int = 20,
    seed: int = 42, pred_col: str = "predicted_tier", label_col: str = "label",
    source_col: str = "source",
) -> dict[str, Any]:
    """Opt-in balanced review preparation; never evidence of completed review.

    Sources use first-appearance order. Uncapped equal quotas (remainder to
    earlier sources) are reported as target. Actual allocation uses capped
    round-robin, skipping exhausted sources and redistributing their quota.
    Missing sources form one bucket, distinct from every literal source name.
    Rows require unique nonempty string IDs and string-or-missing sources.
    See examples/error_review_sampling_README.md for the sampling limitations.
    """
    limits = {"under_route": n_under, "over_route": n_over}
    if any(isinstance(n, (bool, np.bool_)) or not isinstance(n, Integral) or n < 0
           for n in limits.values()):
        raise ValueError("Sample sizes must be nonnegative integers")
    if isinstance(seed, (bool, np.bool_)) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if any(not isinstance(col, str) or not col for col in (pred_col, label_col, source_col)):
        raise ValueError("Column names must be nonempty strings")

    groups: dict[tuple[bool, str], dict[str, list[Mapping[str, Any]]]] = {}
    seen: set[str] = set()
    for row in rows:
        identifier = row.get("id")
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            raise ValueError("Rows require unique nonempty string IDs")
        seen.add(identifier)
        source = row.get(source_col)
        missing = _is_missing_scalar(source)
        if not missing and not isinstance(source, str):
            raise ValueError("Sources must be strings or missing")
        key = (missing, "" if missing else source)
        pools = groups.setdefault(key, {route: [] for route in limits})
        route = classify_route_error(row.get(pred_col), row.get(label_col))
        if route in pools:
            pools[route].append(row)

    rng = np.random.default_rng(int(seed))
    samples: dict[str, list[dict[str, Any]]] = {}
    accounting, overall = [], []
    for route, requested in limits.items():
        available = [len(pools[route]) for pools in groups.values()]
        allocated = [0] * len(groups)
        remaining = min(int(requested), sum(available))
        # Each pass gives one slot to each non-exhausted source. This covers
        # every eligible source before giving any source a second slot.
        while remaining:
            for index, capacity in enumerate(available):
                if allocated[index] < capacity:
                    allocated[index] += 1
                    remaining -= 1
                    if not remaining:
                        break
        base, extra = divmod(int(requested), len(groups)) if groups else (0, 0)
        samples[route] = []
        for index, ((missing, source), pools) in enumerate(groups.items()):
            pool = pools[route]
            indices = rng.choice(len(pool), size=allocated[index], replace=False)
            samples[route].extend(dict(pool[i], review_status="not_reviewed") for i in indices)
            accounting.append({"route": route, "source": None if missing else source,
                               "source_missing": missing, "target": base + (index < extra),
                               "available": available[index], "selected": allocated[index]})
        selected = len(samples[route])
        overall.append({"route": route, "target": int(requested),
                        "available": sum(available), "selected": selected,
                        "shortfall": int(requested) - selected})
    return {"samples": samples,
            "by_source": pd.DataFrame(accounting, columns=[
                "route", "source", "source_missing", "target", "available", "selected"]),
            "overall": pd.DataFrame(overall)}


def analyze_non_monotonicity(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Count weaker-only successes among jointly observed booleans for each pair.

    Each pair has a count, a ``_denominator``, a ``_rate`` and the available
    matching ``_ids`` in input order, both overall and per source.
    """
    def summarize(group: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {"n_rows": len(group)}
        for weak, strong in _PAIRS:
            name = f"{weak}_ok_{strong}_wrong"
            observed = matches = 0
            ids = []
            for row in group:
                weaker = row.get(f"correct_{weak}")
                stronger = row.get(f"correct_{strong}")
                if not isinstance(weaker, (bool, np.bool_)) or not isinstance(stronger, (bool, np.bool_)):
                    continue
                observed += 1
                if weaker and not stronger:
                    matches += 1
                    if pd.notna(row.get("id")):
                        ids.append(str(row["id"]))
            result[name] = matches
            result[f"{name}_denominator"] = observed
            result[f"{name}_rate"] = matches / observed if observed else None
            result[f"{name}_ids"] = ids
        return result

    return {"n_rows": len(rows), **_summaries(rows, "source", summarize)}


def plot_error_analysis_figures(
    confusion_df: pd.DataFrame, by_source_df: pd.DataFrame, out_dir: str | Path
) -> dict[str, Path]:
    """Save an annotated count matrix and per-source percentages for valid pairs."""
    missing_tiers = [tier for tier in TIERS if tier not in confusion_df.index]
    missing_labels = [label for label in LABELS if label not in confusion_df.columns]
    if missing_tiers or missing_labels:
        raise ValueError(
            f"confusion_df must contain tiers {TIERS} and labels {LABELS}; "
            f"missing tiers={missing_tiers}, labels={missing_labels}"
        )

    if by_source_df.empty and len(by_source_df.columns) == 0:
        plot_by_source = pd.DataFrame(columns=list(_REQUIRED_BY_SOURCE_COLUMNS), dtype=object)
    else:
        missing_cols = [col for col in _REQUIRED_BY_SOURCE_COLUMNS if col not in by_source_df.columns]
        if missing_cols:
            raise ValueError(f"by_source_df is missing required columns: {missing_cols}")
        plot_by_source = by_source_df

    counts = confusion_df.loc[list(TIERS), list(LABELS)].to_numpy(dtype=int)
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    paths = {name: directory / f"{name}.png" for name in ("confusion_matrix", "error_rates_by_source")}

    figure, axis = plt.subplots(figsize=(6, 4), layout="constrained")
    try:
        image = axis.imshow(counts, cmap="Blues", vmin=0, vmax=max(1, counts.max()))
        figure.colorbar(image, ax=axis, label="Rows")
        axis.set(xticks=LABELS, yticks=TIERS, xlabel="True label", ylabel="Predicted tier",
                 title="Routing confusion matrix")
        for (predicted, label), count in np.ndenumerate(counts):
            axis.text(label, predicted, str(count), ha="center", va="center",
                      color="white" if image.norm(count) > 0.55 else "black")
        figure.savefig(paths["confusion_matrix"], dpi=150)
    finally:
        plt.close(figure)

    figure, axis = plt.subplots(figsize=(max(7, 1.6 * len(plot_by_source)), 4), layout="constrained")
    try:
        positions = np.arange(len(plot_by_source))
        for offset, route, label in (
            (-0.2, "under_route", "Under-route"), (0.2, "over_route", "Over-route")
        ):
            rates = pd.to_numeric(plot_by_source[f"{route}_rate"]).to_numpy(dtype=float, na_value=np.nan)
            bars = axis.bar(positions + offset, rates * 100, width=0.4, label=label)
            axis.bar_label(bars, fmt="%.1f%%", padding=3)
        unavailable = plot_by_source[["under_route_rate", "over_route_rate"]].isna().all(axis=1)
        for position in positions[unavailable]:
            axis.text(position, 0.02, "N/A", ha="center", transform=axis.get_xaxis_transform())
        source_labels = plot_by_source["source"].astype(str).tolist()
        if "source_is_missing" in plot_by_source:
            # Quote literal names so '<missing>' remains visually distinct too.
            source_labels = [MISSING_SOURCE if missing else repr(source)
                             for source, missing in zip(source_labels, plot_by_source["source_is_missing"])]
        axis.set_xticks(positions, source_labels, rotation=20, ha="right")
        if len(positions):
            axis.set_xlim(-0.5, len(positions) - 0.5)
            axis.legend(loc="upper left", bbox_to_anchor=(1, 1))
        else:
            axis.text(0.5, 0.5, "No observations", ha="center", transform=axis.transAxes)
        axis.set(ylabel="Share of valid pairs (%)", xlabel="Source", title="Routing errors by source")
        axis.set_ylim(bottom=0, top=min(110, max(1, axis.get_ylim()[1] * 1.15)))
        figure.savefig(paths["error_rates_by_source"], dpi=150)
    finally:
        plt.close(figure)
    return paths
