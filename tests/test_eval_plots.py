"""Offline unit tests for eval.plots Pareto metrics, charts, and CLI."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from eval.plots import (
    compute_oracle_baseline,
    compute_pareto_metrics,
    compute_reliability_bins,
    main as plots_main,
    plot_cost_accuracy_pareto,
    plot_latency_accuracy_pareto,
    plot_reliability_diagram,
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _sample_baselines() -> dict[str, dict[str, float]]:
    return {
        "B0_local": {"accuracy": 0.50, "cost_total_usd": 0.0, "latency_mean_s": 0.8},
        "B1_flash": {"accuracy": 0.90, "cost_total_usd": 0.50, "latency_mean_s": 1.6},
        "B2_pro": {"accuracy": 1.00, "cost_total_usd": 1.00, "latency_mean_s": 3.2},
        "Oracle": {"accuracy": 1.00, "cost_total_usd": 0.20, "latency_mean_s": 1.1},
    }


def test_compute_pareto_metrics_linear_curve() -> None:
    baselines = _sample_baselines()
    sweep = pd.DataFrame(
        [
            {"threshold": 0.1, "cost_total_usd": 0.00, "accuracy": 0.50},
            {"threshold": 0.3, "cost_total_usd": 0.30, "accuracy": 0.65},
            {"threshold": 0.5, "cost_total_usd": 0.50, "accuracy": 0.75},
            {"threshold": 0.8, "cost_total_usd": 0.80, "accuracy": 0.90},
            {"threshold": 0.95, "cost_total_usd": 1.00, "accuracy": 1.00},
        ]
    )
    metrics = compute_pareto_metrics(sweep, baselines)
    assert math.isclose(metrics["apgr"], 0.5, abs_tol=1e-9)
    assert math.isclose(metrics["cpt_50"], 0.5, abs_tol=1e-9)
    assert math.isclose(metrics["cpt_80"], 0.8, abs_tol=1e-9)
    assert math.isclose(metrics["acc_at_30pct_b2_cost"], 0.65, abs_tol=1e-9)
    # Must serialize cleanly without NaN/Inf
    json.dumps(metrics, allow_nan=False)


def test_compute_pareto_metrics_concave_and_duplicate_costs() -> None:
    baselines = _sample_baselines()
    # Unsorted with duplicate cost=0.20 (accuracies 0.70 and 0.80 -> envelope picks 0.80)
    sweep = pd.DataFrame(
        [
            {"threshold": 0.6, "cost_total_usd": 0.40, "accuracy": 0.95},
            {"threshold": 0.2, "cost_total_usd": 0.20, "accuracy": 0.70},
            {"threshold": 0.3, "cost_total_usd": 0.20, "accuracy": 0.80},
            {"threshold": 0.1, "cost_total_usd": 0.00, "accuracy": 0.50},
        ]
    )
    metrics = compute_pareto_metrics(sweep, baselines)
    # At x=0.20, acc=0.80 => PGR = (0.80 - 0.50) / 0.50 = 0.60 >= 0.50 => cpt_50 = 0.20
    # At x=0.40, acc=0.95 => PGR = (0.95 - 0.50) / 0.50 = 0.90 >= 0.80 => cpt_80 = 0.40
    # Best acc at cost <= 0.30 is 0.80
    assert math.isclose(metrics["cpt_50"], 0.20, abs_tol=1e-9)
    assert math.isclose(metrics["cpt_80"], 0.40, abs_tol=1e-9)
    assert math.isclose(metrics["acc_at_30pct_b2_cost"], 0.80, abs_tol=1e-9)
    # Trapezoid over (0, 0), (0.2, 0.6), (0.4, 0.9), (1.0, 1.0):
    # 0.2*(0+0.6)/2 + 0.2*(0.6+0.9)/2 + 0.6*(0.9+1.0)/2 = 0.06 + 0.15 + 0.57 = 0.78
    assert math.isclose(metrics["apgr"], 0.78, abs_tol=1e-9)


def test_compute_pareto_metrics_ideal_router() -> None:
    baselines = _sample_baselines()
    sweep = pd.DataFrame([{"threshold": 0.5, "cost_total_usd": 0.0, "accuracy": 1.0}])
    metrics = compute_pareto_metrics(sweep, baselines)
    assert math.isclose(metrics["apgr"], 1.0, abs_tol=1e-9)
    assert math.isclose(metrics["cpt_50"], 0.0, abs_tol=1e-9)
    assert math.isclose(metrics["cpt_80"], 0.0, abs_tol=1e-9)
    assert math.isclose(metrics["acc_at_30pct_b2_cost"], 1.0, abs_tol=1e-9)


def test_compute_pareto_metrics_none_edge_cases() -> None:
    baselines = _sample_baselines()

    # Never reaches 80% gap, and all points > 30% B2 cost
    sweep_partial = pd.DataFrame(
        [
            {"threshold": 0.5, "cost_total_usd": 0.40, "accuracy": 0.75},  # PGR=0.50
            {"threshold": 0.7, "cost_total_usd": 0.60, "accuracy": 0.85},  # PGR=0.70
        ]
    )
    m_partial = compute_pareto_metrics(sweep_partial, baselines)
    assert math.isclose(m_partial["cpt_50"], 0.40, abs_tol=1e-9)
    assert m_partial["cpt_80"] is None
    assert m_partial["acc_at_30pct_b2_cost"] is None
    assert m_partial["apgr"] is not None

    # Never reaches 50% gap
    sweep_low = pd.DataFrame([{"threshold": 0.5, "cost_total_usd": 0.10, "accuracy": 0.60}])
    m_low = compute_pareto_metrics(sweep_low, baselines)
    assert m_low["cpt_50"] is None
    assert m_low["cpt_80"] is None
    assert math.isclose(m_low["acc_at_30pct_b2_cost"], 0.60, abs_tol=1e-9)

    # Empty sweep
    m_empty = compute_pareto_metrics(pd.DataFrame(columns=["cost_total_usd", "accuracy"]), baselines)
    assert m_empty["apgr"] is None
    assert m_empty["cpt_50"] is None
    assert m_empty["cpt_80"] is None
    assert m_empty["acc_at_30pct_b2_cost"] is None

    # Zero accuracy gap (B2 <= B0)
    flat_baselines = {
        "B0_local": {"accuracy": 0.80, "cost_total_usd": 0.0},
        "B2_pro": {"accuracy": 0.80, "cost_total_usd": 1.0},
    }
    m_flat = compute_pareto_metrics(sweep_low, flat_baselines)
    assert m_flat["apgr"] is None
    assert m_flat["cpt_50"] is None
    assert m_flat["cpt_80"] is None
    assert math.isclose(m_flat["acc_at_30pct_b2_cost"], 0.60, abs_tol=1e-9)

    # Zero B2 cost
    zero_cost_baselines = {
        "B0_local": {"accuracy": 0.50, "cost_total_usd": 0.0},
        "B2_pro": {"accuracy": 1.00, "cost_total_usd": 0.0},
    }
    m_zero = compute_pareto_metrics(sweep_low, zero_cost_baselines)
    assert m_zero["apgr"] is None
    assert m_zero["cpt_50"] is None
    assert m_zero["cpt_80"] is None
    assert m_zero["acc_at_30pct_b2_cost"] is None


def test_compute_oracle_baseline() -> None:
    rows = [
        # local correct -> picks local
        {
            "correct_local": True, "cost_usd_local": 0.0, "latency_s_local": 1.0,
            "correct_flash": True, "cost_usd_flash": 0.1, "latency_s_flash": 2.0,
            "correct_pro": True, "cost_usd_pro": 0.5, "latency_s_pro": 4.0,
        },
        # flash cheapest correct -> picks flash
        {
            "correct_local": False, "cost_usd_local": 0.0, "latency_s_local": 1.0,
            "correct_flash": True, "cost_usd_flash": 0.1, "latency_s_flash": 2.0,
            "correct_pro": True, "cost_usd_pro": 0.5, "latency_s_pro": 4.0,
        },
        # none correct -> falls back to pro
        {
            "correct_local": False, "cost_usd_local": 0.0, "latency_s_local": 1.0,
            "correct_flash": False, "cost_usd_flash": 0.1, "latency_s_flash": 2.0,
            "correct_pro": False, "cost_usd_pro": 0.5, "latency_s_pro": 4.0,
        },
    ]
    oracle = compute_oracle_baseline(rows)
    assert oracle["scope_rows"] == 3
    assert oracle["correct_count"] == 2
    assert math.isclose(oracle["accuracy"], 2 / 3, abs_tol=1e-9)
    assert math.isclose(oracle["cost_total_usd"], 0.6, abs_tol=1e-9)
    assert math.isclose(oracle["latency_mean_s"], (1.0 + 2.0 + 4.0) / 3, abs_tol=1e-9)
    assert (oracle["tier0_calls"], oracle["tier1_calls"], oracle["tier2_calls"]) == (1, 1, 1)


def _assert_valid_png(path: Path) -> None:
    assert path.exists()
    data = path.read_bytes()
    assert len(data) > 100
    assert data[:8] == PNG_MAGIC


def test_plot_cost_and_latency_pareto_produce_valid_pngs(tmp_path: Path) -> None:
    baselines = _sample_baselines()
    sweep = pd.DataFrame(
        [
            {"threshold": 0.1, "cost_total_usd": 0.00, "latency_mean_s": 0.8, "accuracy": 0.50},
            {"threshold": 0.4, "cost_total_usd": 0.25, "latency_mean_s": 1.3, "accuracy": 0.80},
            {"threshold": 0.7, "cost_total_usd": 0.55, "latency_mean_s": 2.0, "accuracy": 0.94},
            {"threshold": 0.9, "cost_total_usd": 0.95, "latency_mean_s": 3.0, "accuracy": 0.99},
        ]
    )
    cost_out = plot_cost_accuracy_pareto(
        {"R2_tfidf (Train OOF)": sweep},
        baselines,
        tmp_path / "cost_accuracy_pareto.png",
    )
    lat_out = plot_latency_accuracy_pareto(
        {"R2_tfidf (Train OOF)": sweep},
        baselines,
        tmp_path / "latency_accuracy_pareto.png",
    )
    _assert_valid_png(cost_out)
    _assert_valid_png(lat_out)

    # Latency plot with no latency observations still creates a valid diagnostic PNG
    sweep_no_lat = sweep.drop(columns=["latency_mean_s"])
    baselines_no_lat = {
        k: {kk: vv for kk, vv in v.items() if kk != "latency_mean_s"}
        for k, v in baselines.items()
    }
    lat_missing_out = plot_latency_accuracy_pareto(
        {"R2_tfidf": sweep_no_lat},
        baselines_no_lat,
        tmp_path / "latency_missing.png",
    )
    _assert_valid_png(lat_missing_out)


def test_cli_generates_pngs_and_strict_json(tmp_path: Path) -> None:
    audit_path = tmp_path / "audit.json"
    sweep_path = tmp_path / "threshold_sweep.csv"
    out_dir = tmp_path / "out"

    audit_payload = {
        "split": "train",
        "scope_rows": 100,
        "threshold_sweep_diagnostic_only": True,
        "policy_comparison": [
            {"policy": "B0_local", "accuracy": 0.50, "cost_total_usd": 0.0, "cost_mean_usd": 0.0},
            {"policy": "B1_flash", "accuracy": 0.90, "cost_total_usd": 0.5, "cost_mean_usd": 0.005},
            {"policy": "B2_pro", "accuracy": 1.00, "cost_total_usd": 1.0, "cost_mean_usd": 0.01},
        ],
    }
    audit_path.write_text(json.dumps(audit_payload), encoding="utf-8")
    pd.DataFrame(
        [
            {"threshold": 0.1, "cost_total_usd": 0.0, "accuracy": 0.50},
            {"threshold": 0.5, "cost_total_usd": 0.25, "accuracy": 0.80},
            {"threshold": 0.8, "cost_total_usd": 0.50, "accuracy": 0.92},
        ]
    ).to_csv(sweep_path, index=False)

    exit_code = plots_main(
        [
            "--r2-audit",
            str(audit_path),
            "--r2-sweep",
            str(sweep_path),
            "--out-dir",
            str(out_dir),
        ]
    )
    assert exit_code == 0
    _assert_valid_png(out_dir / "cost_accuracy_pareto.png")
    _assert_valid_png(out_dir / "latency_accuracy_pareto.png")

    summary_path = out_dir / "pareto_summary.json"
    assert summary_path.exists()
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    r2_metrics = summary["routers"]["R2_tfidf (Train OOF)"]
    assert math.isclose(r2_metrics["cpt_50"], 0.25, abs_tol=1e-9)
    assert math.isclose(r2_metrics["cpt_80"], 0.50, abs_tol=1e-9)
    assert math.isclose(r2_metrics["acc_at_30pct_b2_cost"], 0.80, abs_tol=1e-9)


def test_compute_reliability_bins_perfect_calibration() -> None:
    y_true = [0, 0, 1, 1, 0, 1]
    y_prob = [0.0, 0.0, 1.0, 1.0, 0.5, 0.5]
    result = compute_reliability_bins(y_true, y_prob, n_bins=10)

    assert result["n_total"] == 6
    assert result["n_valid"] == 6
    assert result["n_skipped"] == 0
    assert result["n_bins"] == 10
    assert math.isclose(result["ece"], 0.0, abs_tol=1e-12)
    assert math.isclose(result["mce"], 0.0, abs_tol=1e-12)
    # Brier: (0 + 0 + 0 + 0 + 0.25 + 0.25) / 6 = 0.5 / 6
    assert math.isclose(result["brier"], 0.5 / 6.0, abs_tol=1e-12)
    assert len(result["bins"]) == 10
    assert result["bins"][0]["count"] == 2
    assert result["bins"][5]["count"] == 2
    assert result["bins"][9]["count"] == 2
    json.dumps(result, allow_nan=False)


def test_compute_reliability_bins_miscalibrated_and_validation() -> None:
    # Bin 1 ([0.1, 0.2)): 2 samples p=0.1, y=[0, 0] -> mean_pred=0.1, frac_pos=0.0, gap=0.1
    # Bin 8 ([0.8, 0.9)): 4 samples p=0.8, y=[0, 0, 1, 1] -> mean_pred=0.8, frac_pos=0.5, gap=0.3
    y_true = [0, 0, 0, 0, 1, 1]
    y_prob = [0.1, 0.1, 0.8, 0.8, 0.8, 0.8]
    result = compute_reliability_bins(y_true, y_prob, n_bins=10)

    expected_ece = (2.0 / 6.0) * 0.1 + (4.0 / 6.0) * 0.3
    expected_brier = (2 * (0.1**2) + 2 * (0.8**2) + 2 * (0.2**2)) / 6.0
    assert math.isclose(result["ece"], expected_ece, abs_tol=1e-12)
    assert math.isclose(result["mce"], 0.3, abs_tol=1e-12)
    assert math.isclose(result["brier"], expected_brier, abs_tol=1e-12)

    with pytest.raises(ValueError, match="binary"):
        compute_reliability_bins([0, 2], [0.2, 0.8])
    with pytest.raises(ValueError, match=r"\[0, 1\]"):
        compute_reliability_bins([0, 1], [0.2, 1.2])
    with pytest.raises(ValueError, match="same length"):
        compute_reliability_bins([0, 1], [0.5])
    with pytest.raises(ValueError, match="n_bins"):
        compute_reliability_bins([0, 1], [0.2, 0.8], n_bins=0)


def test_compute_reliability_bins_cascade_nan_none_and_empty() -> None:
    y_true = [None, float("nan"), 0, 1, 1, None, 0]
    y_prob = [0.4, 0.9, 0.2, 0.8, np.nan, 0.7, float("inf")]
    result = compute_reliability_bins(y_true, y_prob, n_bins=5)

    # Only indices 2 (0, 0.2) and 3 (1, 0.8) are valid
    assert result["n_total"] == 7
    assert result["n_valid"] == 2
    assert result["n_skipped"] == 5
    assert math.isclose(result["ece"], 0.2, abs_tol=1e-12)
    assert math.isclose(result["mce"], 0.2, abs_tol=1e-12)
    assert math.isclose(result["brier"], 0.04, abs_tol=1e-12)

    # All skipped / empty -> None metrics, never coerced to 0
    all_skipped = compute_reliability_bins([None, np.nan], [0.5, None], n_bins=5)
    assert all_skipped["n_valid"] == 0
    assert all_skipped["n_skipped"] == 2
    assert all_skipped["ece"] is None
    assert all_skipped["mce"] is None
    assert all_skipped["brier"] is None
    assert len(all_skipped["bins"]) == 5
    json.dumps(all_skipped, allow_nan=False)

    empty = compute_reliability_bins([], [], n_bins=4)
    assert empty["n_total"] == 0
    assert empty["n_valid"] == 0
    assert empty["ece"] is None
    assert empty["brier"] is None
    json.dumps(empty, allow_nan=False)


def test_plot_reliability_diagram_produces_valid_png_and_metadata(tmp_path: Path) -> None:
    out_path = tmp_path / "reliability_diagram.png"
    meta = plot_reliability_diagram(
        {
            "Uncalibrated": {
                "y_true": [0, 0, 0, 1, 1, 1],
                "y_prob": [0.2, 0.3, 0.4, 0.6, 0.7, 0.8],
            },
            "Platt (sigmoid)": (
                [0, 0, 1, 1, None],
                [0.1, 0.1, 0.9, 0.9, 0.5],
            ),
            "Skipped cascade": compute_reliability_bins([None, None], [0.3, 0.7], n_bins=5),
        },
        out_path,
        n_bins=5,
        title="Router Calibration — Validation Diagnostic",
        show_counts=True,
    )

    saved_path = Path(meta["output_path"])
    assert saved_path == out_path
    _assert_valid_png(saved_path)
    assert meta["size_bytes"] > 100
    assert meta["curves"]["Platt (sigmoid)"]["n_valid"] == 4
    assert meta["curves"]["Platt (sigmoid)"]["n_skipped"] == 1
    assert meta["curves"]["Skipped cascade"]["ece"] is None
    assert meta["curves"]["Skipped cascade"]["brier"] is None
    json.dumps(meta, allow_nan=False)
