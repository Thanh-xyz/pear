"""Train-only 5-fold GroupKFold calibration audit for R3 BGE-M3 MLP on 366 train rows.

Compares uncalibrated, Platt/Sigmoid-calibrated, and Isotonic-calibrated ``EmbeddingRouter``
MLP heads against ``R3_bge_knn20`` and ``R2_tfidf_binary`` on the 366 assigned ``train`` rows
(zero ``val``/``test`` rows, zero cross-fold ``group_id`` leakage). Never downloads weights
or accesses the network.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Mapping

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from eval.plots import compute_oracle_baseline, compute_pareto_metrics
from eval.simulate import simulate_router
from scripts.audit_r3_embed import (
    DEFAULT_DATASET_JSONL,
    DEFAULT_EMB_IDS,
    DEFAULT_EMB_MANIFEST,
    DEFAULT_EMB_NPY,
    DEFAULT_SWEEP_THRESHOLDS,
    TARGET_COLUMNS,
    TIERS,
    _PrecomputedOOFScoreRouter,
    _display_path,
    _fixed_tier_baseline,
    _sha256,
    load_and_verify_embeddings,
    load_train_labeled,
)
from src.routers.base import Router, validate_threshold
from src.routers.embed import EmbeddingRouter
from src.routers.tfidf import TfidfRouter

DEFAULT_LABELS_JSONL = Path(
    "data/responses/resumable-labels-v1/snapshots/"
    "08f6bac5c5f14d78bf21a8aa0281e15e/labels.jsonl"
)
DEFAULT_OUT_DIR = Path("data/processed/audits/2026-12-10/r3-calibration-train366")


def compute_ece_and_bins(
    y_true: np.ndarray,
    y_score: np.ndarray,
    n_bins: int = 10,
) -> tuple[float, list[dict[str, Any]]]:
    """Compute uniform-width n-bin Expected Calibration Error (ECE) and reliability bins."""
    y_t = np.asarray(y_true, dtype=float)
    y_s = np.clip(np.asarray(y_score, dtype=float), 0.0, 1.0)
    n = len(y_t)
    if n == 0:
        raise ValueError("Cannot compute ECE on empty arrays")

    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    bin_indices = np.clip((y_s * n_bins).astype(int), 0, n_bins - 1)

    ece = 0.0
    bins: list[dict[str, Any]] = []
    for b in range(n_bins):
        mask = bin_indices == b
        count = int(mask.sum())
        lower = float(bin_edges[b])
        upper = float(bin_edges[b + 1])
        if count > 0:
            mean_pred = float(np.mean(y_s[mask]))
            emp_acc = float(np.mean(y_t[mask]))
            gap = abs(emp_acc - mean_pred)
            ece += (count / n) * gap
        else:
            mean_pred = None
            emp_acc = None
            gap = None
        bins.append(
            {
                "bin_index": b,
                "bin_lower": round(lower, 4),
                "bin_upper": round(upper, 4),
                "count": count,
                "mean_pred": mean_pred,
                "emp_acc": emp_acc,
                "abs_gap": gap,
            }
        )
    return float(ece), bins


def _tier_calibration_metrics(
    frame: pd.DataFrame,
    oof_scores: np.ndarray,
    threshold: float,
    n_bins: int = 10,
) -> dict[str, dict[str, Any]]:
    metrics: dict[str, dict[str, Any]] = {}
    for idx, tier in enumerate(TIERS):
        y_true = frame[f"correct_{tier}"].to_numpy(dtype=bool)
        y_score = oof_scores[:, idx]
        y_pred = y_score >= threshold
        unique_classes = np.unique(y_true)
        roc_auc = (
            float(roc_auc_score(y_true.astype(int), y_score))
            if len(unique_classes) == 2
            else None
        )
        brier = float(np.mean((y_score - y_true.astype(float)) ** 2))
        ece, bins = compute_ece_and_bins(y_true, y_score, n_bins=n_bins)
        metrics[tier] = {
            "scope_rows": int(len(frame)),
            "target_correct": int(y_true.sum()),
            "target_incorrect": int((~y_true).sum()),
            "threshold": float(threshold),
            "accuracy_at_tau": float((y_pred == y_true).mean()),
            "brier_score": brier,
            "ece_10bin": ece,
            "score_mean": float(np.mean(y_score)),
            "score_std": float(np.std(y_score)),
            "roc_auc": roc_auc,
            "reliability_bins": bins,
        }
    return metrics


def build_calibration_router_specs(
    question_cache: Mapping[str, np.ndarray],
    seed: int = 42,
    calibration_cv: int = 3,
    model_name: str = "BAAI/bge-m3",
) -> list[tuple[str, dict[str, Any], Callable[[], Router]]]:
    """Return the 5 router specs for the calibration audit."""
    return [
        (
            "R3_bge_mlp_uncal",
            {
                "family": "R3",
                "router_class": "EmbeddingRouter",
                "head": "mlp",
                "calibration": None,
                "calibration_cv": calibration_cv,
                "use_manual_features": False,
                "random_state": seed,
                "model_name": model_name,
            },
            lambda: EmbeddingRouter(
                head="mlp",
                use_manual_features=False,
                embedding_cache=question_cache,
                calibration=None,
                calibration_cv=calibration_cv,
                random_state=seed,
                model_name=model_name,
            ),
        ),
        (
            "R3_bge_mlp_sigmoid",
            {
                "family": "R3",
                "router_class": "EmbeddingRouter",
                "head": "mlp",
                "calibration": "sigmoid",
                "calibration_cv": calibration_cv,
                "use_manual_features": False,
                "random_state": seed,
                "model_name": model_name,
            },
            lambda: EmbeddingRouter(
                head="mlp",
                use_manual_features=False,
                embedding_cache=question_cache,
                calibration="sigmoid",
                calibration_cv=calibration_cv,
                random_state=seed,
                model_name=model_name,
            ),
        ),
        (
            "R3_bge_mlp_isotonic",
            {
                "family": "R3",
                "router_class": "EmbeddingRouter",
                "head": "mlp",
                "calibration": "isotonic",
                "calibration_cv": calibration_cv,
                "use_manual_features": False,
                "random_state": seed,
                "model_name": model_name,
            },
            lambda: EmbeddingRouter(
                head="mlp",
                use_manual_features=False,
                embedding_cache=question_cache,
                calibration="isotonic",
                calibration_cv=calibration_cv,
                random_state=seed,
                model_name=model_name,
            ),
        ),
        (
            "R3_bge_knn20",
            {
                "family": "R3",
                "router_class": "EmbeddingRouter",
                "head": "knn",
                "n_neighbors": 20,
                "calibration": None,
                "use_manual_features": False,
                "random_state": seed,
                "model_name": model_name,
            },
            lambda: EmbeddingRouter(
                head="knn",
                n_neighbors=20,
                use_manual_features=False,
                embedding_cache=question_cache,
                random_state=seed,
                model_name=model_name,
            ),
        ),
        (
            "R2_tfidf_binary",
            {
                "family": "R2",
                "router_class": "TfidfRouter",
                "mode": "binary",
                "C": 1.0,
                "calibration": None,
                "random_state": seed,
            },
            lambda: TfidfRouter(mode="binary", C=1.0, random_state=seed),
        ),
    ]


def plot_calibration_and_pareto(
    router_results: Mapping[str, dict[str, Any]],
    sweeps_by_name: Mapping[str, pd.DataFrame],
    baselines: Mapping[str, Mapping[str, Any]],
    out_path: Path,
    scope_rows: int,
) -> Path:
    """Render 2-panel figure: Local-tier reliability diagram + Cost-Accuracy Pareto curve."""
    fig, (ax_cal, ax_par) = plt.subplots(1, 2, figsize=(14.5, 6.0), dpi=150)

    # --- Left Panel: Local-tier Reliability Diagram (uncal vs sigmoid vs isotonic) ---
    cal_styles = {
        "R3_bge_mlp_uncal": {"color": "#d62728", "marker": "o", "linestyle": "--"},
        "R3_bge_mlp_sigmoid": {"color": "#1f77b4", "marker": "s", "linestyle": "-"},
        "R3_bge_mlp_isotonic": {"color": "#2ca02c", "marker": "^", "linestyle": "-."},
    }
    ax_cal.plot([0.0, 1.0], [0.0, 1.0], linestyle=":", color="#555555", linewidth=1.3, label="Perfect calibration")

    for name, style in cal_styles.items():
        local_m = router_results[name]["per_tier_oof_metrics"]["local"]
        bins = [b for b in local_m["reliability_bins"] if b["count"] > 0]
        xs = [b["mean_pred"] for b in bins]
        ys = [b["emp_acc"] for b in bins]
        label = f"{name} (Brier={local_m['brier_score']:.3f}, ECE={local_m['ece_10bin']:.3f})"
        ax_cal.plot(
            xs,
            ys,
            color=style["color"],
            marker=style["marker"],
            linestyle=style["linestyle"],
            linewidth=2.0,
            markersize=6.5,
            label=label,
        )

    ax_cal.set_xlim(-0.02, 1.02)
    ax_cal.set_ylim(-0.02, 1.02)
    ax_cal.set_xlabel("Mean Predicted Probability (Local Tier)", fontsize=10.5)
    ax_cal.set_ylabel("Empirical Accuracy (Local Tier)", fontsize=10.5)
    ax_cal.set_title(
        f"Local-Tier Reliability Diagram (10-Bin OOF, n={scope_rows})",
        fontsize=11.5,
        fontweight="bold",
    )
    ax_cal.grid(True, linestyle="--", alpha=0.35)
    ax_cal.legend(loc="lower right", fontsize=8.5, frameon=True)

    # --- Right Panel: Cost-Accuracy Pareto Curve ---
    pareto_styles = {
        "R3_bge_mlp_uncal": {"color": "#d62728", "marker": "o", "linestyle": "--", "linewidth": 1.8},
        "R3_bge_mlp_sigmoid": {"color": "#1f77b4", "marker": "s", "linestyle": "-", "linewidth": 2.2},
        "R3_bge_mlp_isotonic": {"color": "#2ca02c", "marker": "^", "linestyle": "-.", "linewidth": 2.0},
        "R3_bge_knn20": {"color": "#9467bd", "marker": "D", "linestyle": "-", "linewidth": 1.8},
        "R2_tfidf_binary": {"color": "#ff7f0e", "marker": "v", "linestyle": ":", "linewidth": 1.8},
    }

    for name, sweep_df in sweeps_by_name.items():
        style = pareto_styles.get(name, {"color": "#333333", "marker": "o", "linestyle": "-", "linewidth": 1.6})
        ordered = sweep_df.sort_values("cost_total_usd")
        pm = router_results[name]["pareto_metrics"]
        apgr_txt = f"{pm['apgr']:.3f}" if pm["apgr"] is not None else "n/a"
        cpt80_txt = f"{pm['cpt_80']:.2f}" if pm["cpt_80"] is not None else "none"
        ax_par.plot(
            ordered["cost_total_usd"].to_numpy(dtype=float),
            ordered["accuracy"].to_numpy(dtype=float),
            label=f"{name} (APGR={apgr_txt}, CPT80={cpt80_txt})",
            markersize=4.5,
            **style,
        )

    baseline_markers = {
        "B0_local": {"color": "#444444", "marker": "X", "s": 90},
        "B1_flash": {"color": "#17becf", "marker": "P", "s": 90},
        "B2_pro": {"color": "#000000", "marker": "*", "s": 130},
        "Oracle": {"color": "#bcbd22", "marker": "D", "s": 85},
    }
    for b_name, b_style in baseline_markers.items():
        if b_name not in baselines:
            continue
        b_info = baselines[b_name]
        ax_par.scatter(
            [b_info["cost_total_usd"]],
            [b_info["accuracy"]],
            color=b_style["color"],
            marker=b_style["marker"],
            s=b_style["s"],
            zorder=6,
            edgecolors="white",
            linewidths=0.6,
            label=f"{b_name} ({b_info['accuracy']:.3f}, ${b_info['cost_total_usd']:.4f})",
        )

    b0_acc = baselines["B0_local"]["accuracy"]
    b2_acc = baselines["B2_pro"]["accuracy"]
    if b0_acc is not None and b2_acc is not None and b2_acc > b0_acc:
        acc_80 = b0_acc + 0.80 * (b2_acc - b0_acc)
        ax_par.axhline(
            acc_80,
            color="#8c564b",
            linestyle="--",
            linewidth=1.1,
            alpha=0.8,
            label=f"80% B0→B2 target ({acc_80:.3f})",
        )

    ax_par.set_xlabel("Modeled Total Cost (USD, non-billed)", fontsize=10.5)
    ax_par.set_ylabel("Routing Accuracy (5-Fold GroupKFold OOF)", fontsize=10.5)
    ax_par.set_title(
        f"Cost–Accuracy Pareto (Train OOF n={scope_rows}, Diagnostic Only)",
        fontsize=11.5,
        fontweight="bold",
    )
    ax_par.grid(True, linestyle="--", alpha=0.35)
    ax_par.legend(loc="lower right", fontsize=8.0, frameon=True)

    fig.suptitle(
        "R3 BGE-M3 MLP Calibration Audit — 5-Fold GroupKFold Train OOF (0 Val/Test Leakage)",
        fontsize=12.5,
        fontweight="bold",
        y=0.99,
    )
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.95))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


def run_calibration_audit(
    labels_jsonl: Path = DEFAULT_LABELS_JSONL,
    dataset_jsonl: Path = DEFAULT_DATASET_JSONL,
    emb_npy: Path = DEFAULT_EMB_NPY,
    emb_ids: Path = DEFAULT_EMB_IDS,
    emb_manifest: Path = DEFAULT_EMB_MANIFEST,
    out_dir: Path = DEFAULT_OUT_DIR,
    n_splits: int = 5,
    seed: int = 42,
    calibration_cv: int = 3,
    ref_threshold: float = 0.5,
    expected_rows: int | None = 366,
) -> dict[str, Any]:
    ref_threshold = validate_threshold(ref_threshold)
    if n_splits < 2:
        raise ValueError("n_splits must be at least 2")

    frame, load_meta = load_train_labeled(
        labels_path=labels_jsonl,
        dataset_path=dataset_jsonl,
        expected_rows=expected_rows,
    )
    question_cache, emb_meta = load_and_verify_embeddings(
        frame=frame,
        emb_npy=emb_npy,
        emb_ids=emb_ids,
        emb_manifest=emb_manifest,
    )

    groups = frame["group_id"].to_numpy()
    unique_groups = int(frame["group_id"].nunique())
    if unique_groups < n_splits:
        raise ValueError(
            f"Need at least {n_splits} unique groups for GroupKFold, found {unique_groups}"
        )

    splitter = GroupKFold(n_splits=n_splits)
    folds = list(splitter.split(frame, groups=groups))
    fold_summaries = []
    for fold_num, (train_idx, val_idx) in enumerate(folds, start=1):
        train_groups = set(frame.iloc[train_idx]["group_id"])
        val_groups = set(frame.iloc[val_idx]["group_id"])
        overlap = train_groups & val_groups
        assert not overlap, f"GroupKFold fold {fold_num} crossed {len(overlap)} group_id(s)"
        fold_summaries.append(
            {
                "fold": fold_num,
                "train_rows": int(len(train_idx)),
                "oof_rows": int(len(val_idx)),
                "train_groups": int(len(train_groups)),
                "oof_groups": int(len(val_groups)),
                "cross_split_groups": 0,
            }
        )

    baselines = {
        "B0_local": _fixed_tier_baseline(frame, 0, "B0_local"),
        "B1_flash": _fixed_tier_baseline(frame, 1, "B1_flash"),
        "B2_pro": _fixed_tier_baseline(frame, 2, "B2_pro"),
        "Oracle": compute_oracle_baseline(frame),
    }

    router_specs = build_calibration_router_specs(
        question_cache=question_cache,
        seed=seed,
        calibration_cv=calibration_cv,
        model_name=str(emb_meta.get("model_name") or "BAAI/bge-m3"),
    )

    fit_columns = ["question", *TARGET_COLUMNS]
    questions_all = frame["question"].tolist()
    sweep_grid = sorted({*DEFAULT_SWEEP_THRESHOLDS, round(float(ref_threshold), 6)})

    router_results: dict[str, dict[str, Any]] = {}
    sweeps_by_name: dict[str, pd.DataFrame] = {}
    summary_rows: list[dict[str, Any]] = []

    for name, config, factory in router_specs:
        oof_scores = np.empty((len(frame), len(TIERS)), dtype=float)
        for train_idx, val_idx in folds:
            train_df = frame.iloc[train_idx][fit_columns].reset_index(drop=True)
            val_questions = frame.iloc[val_idx]["question"].tolist()
            router = factory().fit(train_df)
            oof_scores[val_idx] = router.predict_proba(val_questions)

        assert np.all(np.isfinite(oof_scores)), f"Non-finite OOF scores for {name}"

        per_tier = _tier_calibration_metrics(frame, oof_scores, ref_threshold, n_bins=10)

        q_to_scores = {q: oof_scores[idx] for idx, q in enumerate(questions_all)}
        oof_wrapper = _PrecomputedOOFScoreRouter(q_to_scores)
        sim_summary, sim_details = simulate_router(
            oof_wrapper, frame, sweep_grid, measure_overhead=False
        )

        correct_by_tau = sim_details.groupby("threshold")["correct"].sum().to_dict()
        sweep_df = sim_summary.copy()
        sweep_df["cost_total_usd"] = sweep_df["cost_usd"]
        sweep_df["cost_mean_usd"] = sweep_df["cost_usd"] / float(len(frame))
        sweep_df["correct_count"] = [
            int(correct_by_tau[tau]) for tau in sweep_df["threshold"].tolist()
        ]
        sweep_df["cost_basis"] = "modeled_non_billed"
        sweep_df["diagnostic_only"] = True
        sweeps_by_name[name] = sweep_df

        pareto = compute_pareto_metrics(sweep_df, baselines)

        ref_rows = sweep_df.loc[np.isclose(sweep_df["threshold"], ref_threshold)]
        assert len(ref_rows) == 1, f"Expected single ref_threshold={ref_threshold} row"
        ref_row = ref_rows.iloc[0]
        ref_policy = {
            "threshold": float(ref_threshold),
            "scope_rows": int(len(frame)),
            "correct_count": int(ref_row["correct_count"]),
            "accuracy": float(ref_row["accuracy"]),
            "cost_total_usd": float(ref_row["cost_total_usd"]),
            "cost_mean_usd": float(ref_row["cost_mean_usd"]),
            "cost_basis": "modeled_non_billed",
            "tier0_calls": int(ref_row["tier0_calls"]),
            "tier1_calls": int(ref_row["tier1_calls"]),
            "tier2_calls": int(ref_row["tier2_calls"]),
            "tier0_share": float(ref_row["tier0_share"]),
            "tier1_share": float(ref_row["tier1_share"]),
            "tier2_share": float(ref_row["tier2_share"]),
        }

        sweep_records = [
            {
                "threshold": float(r["threshold"]),
                "correct_count": int(r["correct_count"]),
                "accuracy": float(r["accuracy"]),
                "cost_total_usd": float(r["cost_total_usd"]),
                "cost_mean_usd": float(r["cost_mean_usd"]),
                "tier0_calls": int(r["tier0_calls"]),
                "tier1_calls": int(r["tier1_calls"]),
                "tier2_calls": int(r["tier2_calls"]),
                "tier0_share": float(r["tier0_share"]),
                "tier1_share": float(r["tier1_share"]),
                "tier2_share": float(r["tier2_share"]),
            }
            for r in sweep_df.to_dict("records")
        ]

        router_results[name] = {
            "config": config,
            "per_tier_oof_metrics": per_tier,
            "ref_policy_tau_0_5": ref_policy,
            "pareto_metrics": pareto,
            "threshold_sweep": sweep_records,
        }

        summary_rows.append(
            {
                "router": name,
                "family": config["family"],
                "head": config.get("head", config["router_class"]),
                "calibration": config.get("calibration") or "none",
                "brier_local": per_tier["local"]["brier_score"],
                "ece_local": per_tier["local"]["ece_10bin"],
                "brier_flash": per_tier["flash"]["brier_score"],
                "ece_flash": per_tier["flash"]["ece_10bin"],
                "brier_pro": per_tier["pro"]["brier_score"],
                "ece_pro": per_tier["pro"]["ece_10bin"],
                "auc_local": per_tier["local"]["roc_auc"],
                "auc_flash": per_tier["flash"]["roc_auc"],
                "auc_pro": per_tier["pro"]["roc_auc"],
                "tau05_accuracy": ref_policy["accuracy"],
                "tau05_correct_count": ref_policy["correct_count"],
                "tau05_cost_total_usd": ref_policy["cost_total_usd"],
                "tau05_cost_pct_b2": (
                    ref_policy["cost_total_usd"] / baselines["B2_pro"]["cost_total_usd"]
                    if baselines["B2_pro"]["cost_total_usd"]
                    else None
                ),
                "apgr": pareto["apgr"],
                "apgr_observed_span": pareto["apgr_observed_span"],
                "cpt_50": pareto["cpt_50"],
                "cpt_80": pareto["cpt_80"],
                "acc_at_30pct_b2_cost": pareto["acc_at_30pct_b2_cost"],
            }
        )

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    fig_path = out_dir / "calibration_and_pareto_train366.png"
    plot_calibration_and_pareto(
        router_results=router_results,
        sweeps_by_name=sweeps_by_name,
        baselines=baselines,
        out_path=fig_path,
        scope_rows=len(frame),
    )

    summary_df = pd.DataFrame(summary_rows)
    summary_csv_path = out_dir / "summary_table.csv"
    summary_df.to_csv(summary_csv_path, index=False)

    audit: dict[str, Any] = {
        "task_id": "ROUTER-03/R3-MLP-CALIBRATION",
        "status": "TRAIN_ONLY_GROUP_OOF_DIAGNOSTIC",
        "diagnostic_only": True,
        "split": "train",
        "scope_rows": int(len(frame)),
        "scope_groups": unique_groups,
        "n_splits": int(n_splits),
        "cross_split_groups_total": 0,
        "val_rows_loaded": 0,
        "test_rows_loaded": 0,
        "seed": int(seed),
        "calibration_cv": int(calibration_cv),
        "ref_threshold": float(ref_threshold),
        "sweep_thresholds": [float(t) for t in sweep_grid],
        "cost_basis": "modeled_non_billed",
        "cost_note": (
            "All cost_usd_* figures are modeled non-billed estimates from labels.jsonl; "
            "actual billed API and local hardware costs are unknown."
        ),
        "source_counts": {k: int(v) for k, v in frame["source"].value_counts().sort_index().items()},
        "label_counts": {str(k): int(v) for k, v in frame["label"].value_counts().sort_index().items()},
        "inputs": {
            "labels_jsonl": {
                "path": _display_path(labels_jsonl),
                "sha256": _sha256(labels_jsonl),
            },
            "dataset_jsonl": {
                "path": _display_path(dataset_jsonl),
                "sha256": _sha256(dataset_jsonl),
            },
            **load_meta,
            "embeddings": emb_meta,
        },
        "folds": fold_summaries,
        "baselines": baselines,
        "routers": router_results,
        "artifacts": {
            "summary_table_csv": _display_path(summary_csv_path),
            "calibration_and_pareto_png": _display_path(fig_path),
        },
        "heldout_metrics": None,
        "limitations": [
            "Train-only diagnostic audit on 366 assigned train rows; zero val/test rows evaluated and no heldout generalization claim.",
            "Calibration (sigmoid/isotonic) is fit strictly inside each outer GroupKFold training fold via CalibratedClassifierCV to avoid leakage.",
            "19-point threshold sweep is on train OOF for diagnostic Pareto visibility only; no heldout threshold tuning.",
            "Severe class imbalance on flash and pro tiers limits statistical power of flash/pro calibration and ROC-AUC.",
        ],
    }

    audit_json_path = out_dir / "audit.json"
    audit_json_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels-jsonl", type=Path, default=DEFAULT_LABELS_JSONL)
    parser.add_argument("--dataset-jsonl", type=Path, default=DEFAULT_DATASET_JSONL)
    parser.add_argument("--emb-npy", type=Path, default=DEFAULT_EMB_NPY)
    parser.add_argument("--emb-ids", type=Path, default=DEFAULT_EMB_IDS)
    parser.add_argument("--emb-manifest", type=Path, default=DEFAULT_EMB_MANIFEST)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--n-splits", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--calibration-cv", type=int, default=3)
    parser.add_argument("--ref-threshold", type=float, default=0.5)
    args = parser.parse_args(argv)

    audit = run_calibration_audit(
        labels_jsonl=args.labels_jsonl,
        dataset_jsonl=args.dataset_jsonl,
        emb_npy=args.emb_npy,
        emb_ids=args.emb_ids,
        emb_manifest=args.emb_manifest,
        out_dir=args.out_dir,
        n_splits=args.n_splits,
        seed=args.seed,
        calibration_cv=args.calibration_cv,
        ref_threshold=args.ref_threshold,
    )
    print(
        json.dumps(
            {
                "task_id": audit["task_id"],
                "scope_rows": audit["scope_rows"],
                "scope_groups": audit["scope_groups"],
                "cross_split_groups_total": audit["cross_split_groups_total"],
                "artifacts": audit["artifacts"],
            },
            indent=2,
            allow_nan=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
