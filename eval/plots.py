"""Pareto metrics and Cost/Latency-Accuracy plots for offline routing evaluation.

Uses matplotlib's non-interactive "Agg" backend so charts can be generated in
headless CI/CLI environments without a display server.
"""
from __future__ import annotations

import argparse
import json
import math
from numbers import Integral, Real
from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

COST_COLUMNS = ("cost_total_usd", "cost_usd", "cost_mean_usd")
LATENCY_COLUMNS = (
    "replay_plus_router_mean_s",
    "model_latency_mean_s",
    "latency_mean_s",
    "latency_s",
    "replay_plus_router_p50_s",
    "model_latency_p50_s",
    "latency_p50_s",
)
TIERS = ("local", "flash", "pro")
_TOL = 1e-12


def _finite_float(value: Any, *, nonnegative: bool = False) -> float | None:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    if nonnegative and number < 0:
        return None
    return number


def _resolve_column(
    columns: Sequence[str],
    candidates: Sequence[str],
) -> str | None:
    col_set = set(columns)
    for name in candidates:
        if name in col_set:
            return name
    return None


def _resolve_baseline_value(
    baseline: Mapping[str, Any] | None,
    candidates: Sequence[str],
    *,
    preferred: str | None = None,
    nonnegative: bool = False,
) -> float | None:
    if not isinstance(baseline, Mapping):
        return None
    if preferred is not None and preferred in baseline:
        val = _finite_float(baseline.get(preferred), nonnegative=nonnegative)
        if val is not None:
            return val
    for key in candidates:
        if key in baseline:
            val = _finite_float(baseline.get(key), nonnegative=nonnegative)
            if val is not None:
                return val
    return None


def compute_oracle_baseline(rows: pd.DataFrame | Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute Oracle baseline: cheapest correct tier (local -> flash -> pro), or pro if none."""
    frame = pd.DataFrame(rows)
    if frame.empty:
        return {
            "policy": "Oracle",
            "scope_rows": 0,
            "correct_count": 0,
            "accuracy": None,
            "cost_total_usd": None,
            "cost_mean_usd": None,
            "cost_missing": 0,
            "cost_basis": "modeled_non_billed",
            "latency_mean_s": None,
            "latency_missing": 0,
            "tier0_calls": 0,
            "tier1_calls": 0,
            "tier2_calls": 0,
            "tier0_share": None,
            "tier1_share": None,
            "tier2_share": None,
        }

    tier_counts = [0, 0, 0]
    correct_count = 0
    costs: list[float] = []
    cost_missing = 0
    latencies: list[float] = []
    latency_missing = 0

    for record in frame.to_dict("records"):
        chosen_idx = 2
        chosen_tier = "pro"
        chosen_correct = False
        for idx, tier in enumerate(TIERS):
            val = record.get(f"correct_{tier}")
            if isinstance(val, (bool, np.bool_)) and bool(val):
                chosen_idx = idx
                chosen_tier = tier
                chosen_correct = True
                break
        if not chosen_correct:
            pro_val = record.get("correct_pro")
            chosen_correct = bool(pro_val) if isinstance(pro_val, (bool, np.bool_)) else False

        tier_counts[chosen_idx] += 1
        if chosen_correct:
            correct_count += 1

        cost = _finite_float(record.get(f"cost_usd_{chosen_tier}"), nonnegative=True)
        if cost is None:
            cost_missing += 1
        else:
            costs.append(cost)

        latency = _finite_float(record.get(f"latency_s_{chosen_tier}"), nonnegative=True)
        if latency is None:
            latency_missing += 1
        else:
            latencies.append(latency)

    n_rows = len(frame)
    cost_total = float(sum(costs)) if cost_missing == 0 and costs else (0.0 if cost_missing == 0 else None)
    cost_mean = (cost_total / n_rows) if cost_total is not None else None
    latency_mean = float(np.mean(latencies)) if latency_missing == 0 and latencies else None

    return {
        "policy": "Oracle",
        "scope_rows": n_rows,
        "correct_count": correct_count,
        "accuracy": correct_count / n_rows,
        "cost_total_usd": cost_total,
        "cost_mean_usd": cost_mean,
        "cost_missing": cost_missing,
        "cost_basis": "modeled_non_billed",
        "latency_mean_s": latency_mean,
        "latency_missing": latency_missing,
        "tier0_calls": tier_counts[0],
        "tier1_calls": tier_counts[1],
        "tier2_calls": tier_counts[2],
        "tier0_share": tier_counts[0] / n_rows,
        "tier1_share": tier_counts[1] / n_rows,
        "tier2_share": tier_counts[2] / n_rows,
    }


def _extract_valid_cost_accuracy_points(
    sweep_df: pd.DataFrame | Sequence[Mapping[str, Any]],
) -> tuple[list[tuple[float, float]], str | None]:
    frame = pd.DataFrame(sweep_df)
    if frame.empty or "accuracy" not in frame.columns:
        return [], None
    cost_col = _resolve_column(list(frame.columns), COST_COLUMNS)
    if cost_col is None:
        return [], None

    points: list[tuple[float, float]] = []
    for row in frame[["accuracy", cost_col]].to_dict("records"):
        acc = _finite_float(row["accuracy"], nonnegative=True)
        cost = _finite_float(row[cost_col], nonnegative=True)
        if acc is not None and cost is not None and acc <= 1.0 + _TOL:
            points.append((cost, min(acc, 1.0)))
    return points, cost_col


def compute_pareto_metrics(
    sweep_df: pd.DataFrame | Sequence[Mapping[str, Any]],
    baselines: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Compute routing Pareto summary metrics against B0_local..B2_pro baselines.

    Returns a JSON-safe dict (no NaN/Inf) with:
    - apgr: Average Performance Gain Ratio over cost fraction [0, 1] vs B0..B2.
    - cpt_50: Minimum modeled cost fraction of B2 reaching >= 50% of B0->B2 gap, or None.
    - cpt_80: Minimum modeled cost fraction of B2 reaching >= 80% of B0->B2 gap, or None.
    - acc_at_30pct_b2_cost: Best observed accuracy at modeled cost <= 30% of B2 cost, or None.
    """
    points, cost_col = _extract_valid_cost_accuracy_points(sweep_df)

    b0 = baselines.get("B0_local") if isinstance(baselines, Mapping) else None
    b2 = baselines.get("B2_pro") if isinstance(baselines, Mapping) else None

    b0_acc = _resolve_baseline_value(b0, ("accuracy",), nonnegative=True)
    b2_acc = _resolve_baseline_value(b2, ("accuracy",), nonnegative=True)
    b0_cost = _resolve_baseline_value(b0, COST_COLUMNS, preferred=cost_col, nonnegative=True)
    b2_cost = _resolve_baseline_value(b2, COST_COLUMNS, preferred=cost_col, nonnegative=True)

    result: dict[str, Any] = {
        "apgr": None,
        "apgr_observed_span": None,
        "cpt_50": None,
        "cpt_80": None,
        "acc_at_30pct_b2_cost": None,
        "n_points": len(points),
        "observed_cost_fraction_min": None,
        "observed_cost_fraction_max": None,
        "b0_accuracy": b0_acc,
        "b2_accuracy": b2_acc,
        "b2_cost_usd": b2_cost,
        "cost_column": cost_col,
    }

    if not points or b2_cost is None or b2_cost <= 0.0:
        return result

    frac_points = [(cost / b2_cost, acc) for cost, acc in points]
    result["observed_cost_fraction_min"] = min(x for x, _ in frac_points)
    result["observed_cost_fraction_max"] = max(x for x, _ in frac_points)

    # Best accuracy at modeled cost <= 30% of B2 cost
    budget_30 = [acc for frac, acc in frac_points if frac <= 0.30 + _TOL]
    result["acc_at_30pct_b2_cost"] = float(max(budget_30)) if budget_30 else None

    if b0_acc is None or b2_acc is None or b2_acc <= b0_acc + _TOL:
        return result

    gap = b2_acc - b0_acc

    def _pgr(acc: float) -> float:
        return (acc - b0_acc) / gap

    eligible_50 = [frac for frac, acc in frac_points if _pgr(acc) >= 0.50 - _TOL]
    eligible_80 = [frac for frac, acc in frac_points if _pgr(acc) >= 0.80 - _TOL]
    result["cpt_50"] = float(min(eligible_50)) if eligible_50 else None
    result["cpt_80"] = float(min(eligible_80)) if eligible_80 else None

    # Upper envelope at each unique cost fraction (best achievable accuracy per cost)
    envelope_obs: dict[float, float] = {}
    for frac, acc in frac_points:
        key = round(frac, 12)
        if key not in envelope_obs or acc > envelope_obs[key]:
            envelope_obs[key] = acc

    obs_sorted = sorted(envelope_obs.items(), key=lambda item: item[0])
    if len(obs_sorted) >= 2 and obs_sorted[-1][0] > obs_sorted[0][0] + _TOL:
        xs_obs = [item[0] for item in obs_sorted]
        ys_obs = [_pgr(item[1]) for item in obs_sorted]
        area_obs = sum(
            (xs_obs[i + 1] - xs_obs[i]) * (ys_obs[i + 1] + ys_obs[i]) / 2.0
            for i in range(len(xs_obs) - 1)
        )
        result["apgr_observed_span"] = float(area_obs / (xs_obs[-1] - xs_obs[0]))

    # APGR over full B0..B2 cost-fraction domain [x_start, 1.0]
    x_start = 0.0 if b0_cost is None else min(max(b0_cost / b2_cost, 0.0), 1.0)
    envelope_full: dict[float, float] = {
        round(frac, 12): acc
        for frac, acc in obs_sorted
        if x_start - _TOL <= frac <= 1.0 + _TOL
    }
    start_key = round(x_start, 12)
    end_key = 1.0
    if start_key not in envelope_full or b0_acc > envelope_full[start_key]:
        envelope_full[start_key] = b0_acc
    if end_key not in envelope_full or b2_acc > envelope_full[end_key]:
        envelope_full[end_key] = b2_acc

    full_sorted = sorted(envelope_full.items(), key=lambda item: item[0])
    domain = full_sorted[-1][0] - full_sorted[0][0]
    if len(full_sorted) >= 2 and domain > _TOL:
        xs = [item[0] for item in full_sorted]
        ys = [_pgr(item[1]) for item in full_sorted]
        area = sum(
            (xs[i + 1] - xs[i]) * (ys[i + 1] + ys[i]) / 2.0
            for i in range(len(xs) - 1)
        )
        result["apgr"] = float(area / domain)

    return result


def _normalize_curves(
    curves: Mapping[str, pd.DataFrame] | pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    if isinstance(curves, pd.DataFrame):
        return {"Router": curves}
    return {str(name): pd.DataFrame(df) for name, df in curves.items()}


def _plot_baselines(
    ax: plt.Axes,
    baselines: Mapping[str, Mapping[str, Any]],
    x_candidates: Sequence[str],
    *,
    preferred_x: str | None = None,
    connect_b0_b2: bool = False,
) -> dict[str, tuple[float, float]]:
    styles: dict[str, dict[str, Any]] = {
        "B0_local": {"marker": "s", "color": "#4c78a8", "s": 90, "zorder": 5, "label": "B0_local"},
        "B1_flash": {"marker": "^", "color": "#f58518", "s": 95, "zorder": 5, "label": "B1_flash"},
        "B2_pro": {"marker": "D", "color": "#e45756", "s": 90, "zorder": 5, "label": "B2_pro"},
        "Oracle": {
            "marker": "*",
            "color": "#eab308",
            "edgecolors": "#713f12",
            "linewidths": 0.9,
            "s": 220,
            "zorder": 6,
            "label": "Oracle",
        },
    }

    plotted: dict[str, tuple[float, float]] = {}
    for name, info in baselines.items():
        x_val = _resolve_baseline_value(info, x_candidates, preferred=preferred_x, nonnegative=True)
        y_val = _resolve_baseline_value(info, ("accuracy",), nonnegative=True)
        if x_val is None or y_val is None:
            continue
        style = styles.get(
            name,
            {"marker": "o", "color": "#72b7b2", "s": 75, "zorder": 4, "label": name},
        )
        ax.scatter([x_val], [y_val], **style)
        ax.annotate(
            name,
            (x_val, y_val),
            textcoords="offset points",
            xytext=(6, -12 if name == "B2_pro" else 6),
            fontsize=8.5,
            fontweight="bold" if name == "Oracle" else "normal",
            color="#1f2937",
        )
        plotted[name] = (x_val, y_val)

    if connect_b0_b2 and "B0_local" in plotted and "B2_pro" in plotted:
        x0, y0 = plotted["B0_local"]
        x2, y2 = plotted["B2_pro"]
        ax.plot(
            [x0, x2],
            [y0, y2],
            linestyle="--",
            color="#9ca3af",
            linewidth=1.1,
            zorder=2,
            label="B0→B2 linear reference",
        )
    return plotted


def plot_cost_accuracy_pareto(
    curves: Mapping[str, pd.DataFrame] | pd.DataFrame,
    baselines: Mapping[str, Mapping[str, Any]],
    out_path: str | Path,
    title: str = "Cost–Accuracy Pareto — Modeled Cost (USD, non-billed) — Train OOF Diagnostic",
) -> Path:
    """Render and save a Cost–Accuracy Pareto chart as a PNG file."""
    curve_map = _normalize_curves(curves)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(9.2, 5.8), dpi=150)
    palette = ["#2563eb", "#059669", "#7c3aed", "#db2777", "#0891b2"]

    preferred_cost_col: str | None = None
    for idx, (label, frame) in enumerate(curve_map.items()):
        cost_col = _resolve_column(list(frame.columns), COST_COLUMNS)
        if cost_col is None or "accuracy" not in frame.columns or frame.empty:
            continue
        if preferred_cost_col is None:
            preferred_cost_col = cost_col
        valid = frame.copy()
        valid["_cost"] = [_finite_float(v, nonnegative=True) for v in valid[cost_col]]
        valid["_acc"] = [_finite_float(v, nonnegative=True) for v in valid["accuracy"]]
        valid = valid.dropna(subset=["_cost", "_acc"])
        if valid.empty:
            continue
        sort_cols = ["_cost", "threshold"] if "threshold" in valid.columns else ["_cost"]
        valid = valid.sort_values(sort_cols)
        color = palette[idx % len(palette)]
        ax.plot(
            valid["_cost"],
            valid["_acc"],
            marker="o",
            markersize=4.5,
            linewidth=2.0,
            color=color,
            label=label,
            zorder=3,
        )
        if "threshold" in valid.columns and len(valid) > 0:
            step = max(1, len(valid) // 5)
            annotate_indices = sorted(set(list(range(0, len(valid), step)) + [len(valid) - 1]))
            for row_pos in annotate_indices:
                row = valid.iloc[row_pos]
                tau = _finite_float(row["threshold"])
                if tau is not None:
                    ax.annotate(
                        f"τ={tau:.2f}",
                        (row["_cost"], row["_acc"]),
                        textcoords="offset points",
                        xytext=(4, 4),
                        fontsize=7.5,
                        color=color,
                        alpha=0.9,
                    )

    plotted_baselines = _plot_baselines(
        ax,
        baselines,
        COST_COLUMNS,
        preferred_x=preferred_cost_col,
        connect_b0_b2=True,
    )

    if "B2_pro" in plotted_baselines and plotted_baselines["B2_pro"][0] > 0:
        cost_30 = 0.30 * plotted_baselines["B2_pro"][0]
        ax.axvline(
            cost_30,
            linestyle=":",
            color="#6b7280",
            linewidth=1.1,
            zorder=1,
            label="30% B2 cost budget",
        )

    ax.set_title(title, fontsize=11.5, fontweight="bold", pad=12)
    ax.set_xlabel("Modeled Cost (USD, non-billed) — Train OOF Diagnostic", fontsize=10)
    ax.set_ylabel("Accuracy", fontsize=10)
    ax.set_ylim(0.0, 1.05)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="lower right", frameon=True, framealpha=0.92, fontsize=8.5)

    fig.tight_layout()
    fig.savefig(out, format="png", dpi=150)
    plt.close(fig)
    return out


def plot_latency_accuracy_pareto(
    curves: Mapping[str, pd.DataFrame] | pd.DataFrame,
    baselines: Mapping[str, Mapping[str, Any]],
    out_path: str | Path,
    title: str = "Latency–Accuracy Pareto — Train OOF Diagnostic",
) -> Path:
    """Render and save a Latency–Accuracy Pareto chart as a PNG file."""
    curve_map = _normalize_curves(curves)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(9.2, 5.8), dpi=150)
    palette = ["#2563eb", "#059669", "#7c3aed", "#db2777", "#0891b2"]

    preferred_lat_col: str | None = None
    plotted_curves = 0
    for idx, (label, frame) in enumerate(curve_map.items()):
        lat_col = _resolve_column(list(frame.columns), LATENCY_COLUMNS)
        if lat_col is None or "accuracy" not in frame.columns or frame.empty:
            continue
        if preferred_lat_col is None:
            preferred_lat_col = lat_col
        valid = frame.copy()
        valid["_lat"] = [_finite_float(v, nonnegative=True) for v in valid[lat_col]]
        valid["_acc"] = [_finite_float(v, nonnegative=True) for v in valid["accuracy"]]
        valid = valid.dropna(subset=["_lat", "_acc"])
        if valid.empty:
            continue
        sort_cols = ["_lat", "threshold"] if "threshold" in valid.columns else ["_lat"]
        valid = valid.sort_values(sort_cols)
        color = palette[idx % len(palette)]
        ax.plot(
            valid["_lat"],
            valid["_acc"],
            marker="o",
            markersize=4.5,
            linewidth=2.0,
            color=color,
            label=label,
            zorder=3,
        )
        plotted_curves += 1

    plotted_baselines = _plot_baselines(
        ax,
        baselines,
        LATENCY_COLUMNS,
        preferred_x=preferred_lat_col,
        connect_b0_b2=True,
    )

    if plotted_curves == 0 and not plotted_baselines:
        ax.text(
            0.5,
            0.5,
            "Latency observations unavailable in supplied sweep/audit.\n"
            "Omitted rather than imputed (unknown != 0).",
            ha="center",
            va="center",
            transform=ax.transAxes,
            fontsize=10.5,
            color="#374151",
            bbox={"boxstyle": "round,pad=0.6", "facecolor": "#f3f4f6", "edgecolor": "#d1d5db"},
        )
    elif plotted_curves == 0:
        ax.text(
            0.02,
            0.04,
            "Note: per-threshold sweep latency not present in sweep CSV;\n"
            "showing observed baseline tier latencies only.",
            ha="left",
            va="bottom",
            transform=ax.transAxes,
            fontsize=8.5,
            color="#374151",
            bbox={"boxstyle": "round,pad=0.4", "facecolor": "#f9fafb", "edgecolor": "#d1d5db"},
        )

    ax.set_title(title, fontsize=11.5, fontweight="bold", pad=12)
    ax.set_xlabel("Observed Mean Latency (s)", fontsize=10)
    ax.set_ylabel("Accuracy", fontsize=10)
    ax.set_ylim(0.0, 1.05)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    if plotted_curves > 0 or plotted_baselines:
        ax.legend(loc="lower right", frameon=True, framealpha=0.92, fontsize=8.5)

    fig.tight_layout()
    fig.savefig(out, format="png", dpi=150)
    plt.close(fig)
    return out


def _load_baselines_from_audit(
    audit: Mapping[str, Any],
    labels_path: Path | None = None,
) -> dict[str, dict[str, Any]]:
    baselines: dict[str, dict[str, Any]] = {}
    for entry in audit.get("policy_comparison", []):
        policy = entry.get("policy")
        if policy in ("B0_local", "B1_flash", "B2_pro", "Oracle"):
            baselines[policy] = dict(entry)

    resolved_labels = labels_path
    if resolved_labels is None:
        raw_path = audit.get("inputs", {}).get("labels_jsonl", {}).get("path")
        if raw_path:
            candidate = Path(raw_path)
            if candidate.exists():
                resolved_labels = candidate

    if resolved_labels is not None and resolved_labels.exists():
        split_filter = audit.get("split")
        status_filter = audit.get("label_status_filter")
        rows: list[dict[str, Any]] = []
        with resolved_labels.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                if split_filter and rec.get("split") != split_filter:
                    continue
                if status_filter and rec.get("label_status") != status_filter:
                    continue
                rows.append(rec)
        expected_rows = audit.get("scope_rows")
        if rows and (expected_rows is None or len(rows) == expected_rows):
            label_df = pd.DataFrame(rows)
            if "Oracle" not in baselines:
                baselines["Oracle"] = compute_oracle_baseline(label_df)
            for policy, tier in (("B0_local", "local"), ("B1_flash", "flash"), ("B2_pro", "pro")):
                if policy in baselines and "latency_mean_s" not in baselines[policy]:
                    lats = [
                        _finite_float(v, nonnegative=True)
                        for v in label_df.get(f"latency_s_{tier}", [])
                    ]
                    if lats and all(v is not None for v in lats):
                        baselines[policy]["latency_mean_s"] = float(np.mean(lats))
    return baselines


def _parse_extra_sweeps(specs: Sequence[str]) -> dict[str, pd.DataFrame]:
    extra: dict[str, pd.DataFrame] = {}
    for spec in specs:
        if "=" not in spec:
            raise ValueError(f"--extra-sweep must be NAME=PATH, got: {spec}")
        name, path_str = spec.split("=", 1)
        extra[name.strip()] = pd.read_csv(path_str.strip())
    return extra


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate Pareto summary metrics and Cost/Latency-Accuracy charts."
    )
    parser.add_argument("--r2-audit", required=True, type=Path, help="Path to R2 audit.json")
    parser.add_argument("--r2-sweep", required=True, type=Path, help="Path to R2 threshold_sweep.csv")
    parser.add_argument("--out-dir", required=True, type=Path, help="Output directory for PNGs and JSON")
    parser.add_argument(
        "--labels-jsonl",
        type=Path,
        default=None,
        help="Optional labels.jsonl to compute exact Oracle baseline and tier latencies",
    )
    parser.add_argument(
        "--r2-label",
        default="R2_tfidf (Train OOF)",
        help="Legend label for the R2 sweep curve",
    )
    parser.add_argument(
        "--extra-sweep",
        action="append",
        default=[],
        help="Optional extra sweep curve in NAME=PATH format (repeatable)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    with args.r2_audit.open("r", encoding="utf-8") as handle:
        audit = json.load(handle)

    r2_sweep = pd.read_csv(args.r2_sweep)
    baselines = _load_baselines_from_audit(audit, labels_path=args.labels_jsonl)

    curves: dict[str, pd.DataFrame] = {args.r2_label: r2_sweep}
    curves.update(_parse_extra_sweeps(args.extra_sweep))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    cost_png = plot_cost_accuracy_pareto(
        curves,
        baselines,
        args.out_dir / "cost_accuracy_pareto.png",
    )
    latency_png = plot_latency_accuracy_pareto(
        curves,
        baselines,
        args.out_dir / "latency_accuracy_pareto.png",
    )

    router_metrics = {
        name: compute_pareto_metrics(df, baselines)
        for name, df in curves.items()
    }
    summary = {
        "task_id": "EVAL-01/PARETO-PLOTS-V1",
        "split": audit.get("split"),
        "scope_rows": audit.get("scope_rows"),
        "diagnostic_only": bool(audit.get("threshold_sweep_diagnostic_only", True)),
        "cost_basis": "modeled_non_billed",
        "cost_note": audit.get(
            "cost_note",
            "Modeled non-billed cost estimates; actual billed API/hardware costs are unknown.",
        ),
        "inputs": {
            "r2_audit": str(args.r2_audit),
            "r2_sweep": str(args.r2_sweep),
        },
        "baselines": baselines,
        "routers": router_metrics,
        "artifacts": {
            "cost_accuracy_pareto_png": str(cost_png),
            "latency_accuracy_pareto_png": str(latency_png),
        },
    }

    summary_path = args.out_dir / "pareto_summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, allow_nan=False, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return 0


def _coerce_binary_target(value: Any) -> float | None:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (bool, np.bool_)):
        return 1.0 if bool(value) else 0.0
    if not isinstance(value, Real):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    if number not in (0.0, 1.0):
        raise ValueError(f"y_true values must be binary (0 or 1), got {value!r}")
    return number


def _coerce_probability(value: Any) -> float | None:
    number = _finite_float(value)
    if number is None:
        return None
    if number < -_TOL or number > 1.0 + _TOL:
        raise ValueError(f"y_prob values must be in [0, 1], got {value!r}")
    return min(1.0, max(0.0, number))


def compute_reliability_bins(
    y_true: Sequence[Any] | np.ndarray | pd.Series,
    y_prob: Sequence[Any] | np.ndarray | pd.Series,
    n_bins: int = 10,
) -> dict[str, Any]:
    """Compute reliability bins, ECE, MCE, and Brier score, filtering non-finite/None pairs."""
    if isinstance(n_bins, (bool, np.bool_)) or not isinstance(n_bins, Integral) or n_bins < 1:
        raise ValueError(f"n_bins must be a positive integer, got {n_bins!r}")
    n_bins_int = int(n_bins)

    y_true_list = list(y_true)
    y_prob_list = list(y_prob)
    if len(y_true_list) != len(y_prob_list):
        raise ValueError(
            f"y_true and y_prob must have the same length ({len(y_true_list)} != {len(y_prob_list)})"
        )

    valid_y: list[float] = []
    valid_p: list[float] = []
    for raw_y, raw_p in zip(y_true_list, y_prob_list):
        y_val = _coerce_binary_target(raw_y)
        p_val = _coerce_probability(raw_p)
        if y_val is None or p_val is None:
            continue
        valid_y.append(y_val)
        valid_p.append(p_val)

    n_total = len(y_true_list)
    n_valid = len(valid_y)
    n_skipped = n_total - n_valid
    edges = np.linspace(0.0, 1.0, n_bins_int + 1)

    if n_valid == 0:
        empty_bins = [
            {
                "bin_index": idx,
                "lower": float(edges[idx]),
                "upper": float(edges[idx + 1]),
                "count": 0,
                "mean_pred": None,
                "frac_pos": None,
                "abs_gap": None,
            }
            for idx in range(n_bins_int)
        ]
        return {
            "n_total": n_total,
            "n_valid": 0,
            "n_skipped": n_skipped,
            "n_bins": n_bins_int,
            "ece": None,
            "mce": None,
            "brier": None,
            "bins": empty_bins,
        }

    ys = np.asarray(valid_y, dtype=float)
    ps = np.asarray(valid_p, dtype=float)
    bin_indices = np.searchsorted(edges[1:-1], ps, side="right")

    bins: list[dict[str, Any]] = []
    ece = 0.0
    mce = 0.0
    for idx in range(n_bins_int):
        mask = bin_indices == idx
        count = int(np.sum(mask))
        if count > 0:
            mean_pred = float(np.mean(ps[mask]))
            frac_pos = float(np.mean(ys[mask]))
            abs_gap = abs(frac_pos - mean_pred)
            ece += (count / n_valid) * abs_gap
            if abs_gap > mce:
                mce = abs_gap
        else:
            mean_pred = None
            frac_pos = None
            abs_gap = None
        bins.append(
            {
                "bin_index": idx,
                "lower": float(edges[idx]),
                "upper": float(edges[idx + 1]),
                "count": count,
                "mean_pred": mean_pred,
                "frac_pos": frac_pos,
                "abs_gap": abs_gap,
            }
        )

    brier = float(np.mean((ps - ys) ** 2))
    return {
        "n_total": n_total,
        "n_valid": n_valid,
        "n_skipped": n_skipped,
        "n_bins": n_bins_int,
        "ece": float(ece),
        "mce": float(mce),
        "brier": brier,
        "bins": bins,
    }


def _resolve_reliability_curve(spec: Any, n_bins: int) -> dict[str, Any]:
    if isinstance(spec, Mapping) and "bins" in spec and "ece" in spec and "brier" in spec:
        return dict(spec)
    if isinstance(spec, Mapping) and "y_true" in spec and "y_prob" in spec:
        return compute_reliability_bins(spec["y_true"], spec["y_prob"], n_bins=n_bins)
    if isinstance(spec, tuple) and len(spec) == 2:
        return compute_reliability_bins(spec[0], spec[1], n_bins=n_bins)
    raise TypeError(
        "Each curve must be a compute_reliability_bins result, "
        "{'y_true': ..., 'y_prob': ...}, or (y_true, y_prob)"
    )


def plot_reliability_diagram(
    curves: Mapping[str, Any],
    output_path: str | Path,
    *,
    n_bins: int = 10,
    title: str = "Reliability Diagram (Calibration)",
    show_counts: bool = False,
) -> dict[str, Any]:
    """Render a multi-curve reliability diagram PNG using the Agg backend and return metadata."""
    if not isinstance(curves, Mapping) or not curves:
        raise ValueError("curves must be a non-empty mapping of label -> curve data")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(7.5, 6.5), dpi=150)
    palette = ["#2563eb", "#059669", "#7c3aed", "#db2777", "#0891b2", "#d97706"]

    ax.plot(
        [0.0, 1.0],
        [0.0, 1.0],
        linestyle="--",
        color="#6b7280",
        linewidth=1.3,
        label="Perfect calibration (y = x)",
        zorder=2,
    )

    curve_summaries: dict[str, dict[str, Any]] = {}
    for idx, (label, spec) in enumerate(curves.items()):
        metrics = _resolve_reliability_curve(spec, n_bins=n_bins)
        curve_summaries[str(label)] = {
            "n_total": metrics["n_total"],
            "n_valid": metrics["n_valid"],
            "n_skipped": metrics["n_skipped"],
            "ece": metrics["ece"],
            "mce": metrics["mce"],
            "brier": metrics["brier"],
        }

        nonempty = [b for b in metrics["bins"] if b["count"] > 0]
        color = palette[idx % len(palette)]
        if nonempty and metrics["ece"] is not None and metrics["brier"] is not None:
            xs = [b["mean_pred"] for b in nonempty]
            ys = [b["frac_pos"] for b in nonempty]
            legend_label = (
                f"{label} (ECE={metrics['ece']:.4f}, "
                f"Brier={metrics['brier']:.4f}, n={metrics['n_valid']})"
            )
            ax.plot(
                xs,
                ys,
                marker="o",
                markersize=5.0,
                linewidth=2.0,
                color=color,
                label=legend_label,
                zorder=3,
            )
            if show_counts:
                for bin_item in nonempty:
                    ax.annotate(
                        f"n={bin_item['count']}",
                        (bin_item["mean_pred"], bin_item["frac_pos"]),
                        textcoords="offset points",
                        xytext=(4, 4),
                        fontsize=7.5,
                        color=color,
                        alpha=0.9,
                    )
        else:
            ax.plot(
                [],
                [],
                color=color,
                linewidth=2.0,
                label=f"{label} (no valid samples)",
            )

    ax.set_title(title, fontsize=11.5, fontweight="bold", pad=12)
    ax.set_xlabel("Mean Predicted Probability (0–1)", fontsize=10.5)
    ax.set_ylabel("Empirical Positive Fraction (0–1)", fontsize=10.5)
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.02)
    ax.tick_params(axis="both", labelsize=9.5)
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=8.5)

    fig.tight_layout()
    fig.savefig(out, format="png", dpi=150)
    plt.close(fig)

    return {
        "output_path": str(out),
        "size_bytes": int(out.stat().st_size),
        "n_bins": int(n_bins),
        "curves": curve_summaries,
    }


if __name__ == "__main__":
    raise SystemExit(main())
