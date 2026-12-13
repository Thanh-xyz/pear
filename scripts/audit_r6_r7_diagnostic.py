"""Offline diagnostic benchmark for R2, R3, R6 (Cascade/Hybrid), and R7 (Cost-Aware) on train OOF.

Strictly split='train' (0 val/test), 5-fold GroupKFold OOF, modeled_non_billed USD.
Also compares all routers against B3 (random local->Pro) and B* Oracle.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from eval.plots import compute_oracle_baseline, compute_pareto_metrics, plot_cost_accuracy_pareto, plot_latency_accuracy_pareto
from src.routers.cascade import sweep_cascade_thresholds
from src.routers.embed import EmbeddingRouter, load_embedding_cache
from src.routers.tfidf import TfidfRouter
from src.routers.threshold import (
    CostAwareThresholdRouter,
    select_threshold_for_target_accuracy,
    select_threshold_under_budget,
)

TIERS = ("local", "flash", "pro")


def _sha256_file(path: Path) -> str:
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_train_rows(labels_path: Path, dataset_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    q_by_id: dict[str, str] = {}
    with dataset_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            q_by_id[str(rec["id"])] = str(rec.get("question") or "")

    rows: list[dict[str, Any]] = []
    with labels_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("split") != "train" or rec.get("label_status") != "assigned":
                continue
            rec = dict(rec)
            rec["question"] = q_by_id[str(rec["id"])]
            rows.append(rec)
    meta = {
        "labels_path": str(labels_path),
        "labels_sha256": _sha256_file(labels_path),
        "dataset_path": str(dataset_path),
        "dataset_sha256": _sha256_file(dataset_path),
        "train_rows": len(rows),
        "train_groups": len({r["group_id"] for r in rows}),
        "val_rows_loaded": 0,
        "test_rows_loaded": 0,
    }
    return rows, meta


def _eval_tier_choices(rows: list[dict[str, Any]], choices: Sequence[int]) -> dict[str, Any]:
    n = len(rows)
    correct = 0
    costs = []
    lats = []
    counts = [0, 0, 0]
    for rec, t_idx in zip(rows, choices):
        t = TIERS[int(t_idx)]
        counts[int(t_idx)] += 1
        if bool(rec[f"correct_{t}"]):
            correct += 1
        costs.append(float(rec[f"cost_usd_{t}"]))
        lats.append(float(rec[f"latency_s_{t}"]))
    return {
        "n_rows": n,
        "correct_count": correct,
        "accuracy": float(correct / n),
        "cost_total_usd": float(sum(costs)),
        "cost_mean_usd": float(np.mean(costs)),
        "latency_mean_s": float(np.mean(lats)),
        "latency_p50_s": float(np.median(lats)),
        "latency_p95_s": float(np.quantile(lats, 0.95)),
        "tier0_share": float(counts[0] / n),
        "tier1_share": float(counts[1] / n),
        "tier2_share": float(counts[2] / n),
    }


def _sweep_prob_matrix(rows: list[dict[str, Any]], probs: np.ndarray, thresholds: Sequence[float]) -> pd.DataFrame:
    out = []
    for tau in thresholds:
        eligible = probs >= tau
        choices = [int(np.argmax(r)) if r.any() else 2 for r in eligible]
        m = _eval_tier_choices(rows, choices)
        m["threshold"] = float(tau)
        out.append(m)
    return pd.DataFrame(out)


def _sweep_r7_lambda(
    rows: list[dict[str, Any]],
    probs: np.ndarray,
    tier_costs: tuple[float, float, float],
    lambdas: Sequence[float],
) -> pd.DataFrame:
    costs = np.asarray(tier_costs, dtype=float)
    norm_costs = costs / np.max(costs) if np.max(costs) > 0 else np.zeros(3)
    out = []
    for lam in lambdas:
        utilities = probs - float(lam) * norm_costs[None, :]
        choices = [int(np.argmax(r)) for r in utilities]
        m = _eval_tier_choices(rows, choices)
        m["threshold"] = float(lam)
        out.append(m)
    return pd.DataFrame(out)


def _oof_probs(rows: list[dict[str, Any]], factory, n_splits: int = 5) -> np.ndarray:
    groups = np.array([r["group_id"] for r in rows])
    gkf = GroupKFold(n_splits=n_splits)
    oof = np.zeros((len(rows), 3), dtype=float)
    for tr_idx, va_idx in gkf.split(rows, groups=groups):
        train_df = pd.DataFrame([rows[i] for i in tr_idx])
        val_q = [rows[i]["question"] for i in va_idx]
        model = factory()
        model.fit(train_df)
        oof[va_idx] = model.predict_proba(val_q)
    return oof


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--embeddings", type=Path, required=True)
    parser.add_argument("--embedding-ids", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    rows, meta = _load_train_rows(args.labels, args.dataset)

    ids_path = args.embedding_ids or args.embeddings.with_name(args.embeddings.stem + "_ids.json")
    id_to_emb = load_embedding_cache(args.embeddings, ids_path)
    q_to_emb = {r["question"]: id_to_emb[str(r["id"])] for r in rows if str(r["id"]) in id_to_emb}

    # Baselines
    b0 = _eval_tier_choices(rows, [0] * len(rows))
    b1 = _eval_tier_choices(rows, [1] * len(rows))
    b2 = _eval_tier_choices(rows, [2] * len(rows))
    oracle = compute_oracle_baseline(rows)
    baselines = {
        "B0_local": b0,
        "B1_flash": b1,
        "B2_pro": b2,
        "Oracle": oracle,
    }
    tier_costs = (b0["cost_mean_usd"], b1["cost_mean_usd"], b2["cost_mean_usd"])

    # B3 linear expected reference (always APGR = 0.5000 by definition)
    b3_rows = []
    for i in range(11):
        p = round(i * 0.1, 1)
        b3_rows.append({
            "threshold": p,
            "accuracy": (1.0 - p) * b0["accuracy"] + p * b2["accuracy"],
            "cost_total_usd": (1.0 - p) * b0["cost_total_usd"] + p * b2["cost_total_usd"],
            "cost_mean_usd": (1.0 - p) * b0["cost_mean_usd"] + p * b2["cost_mean_usd"],
            "latency_mean_s": (1.0 - p) * b0["latency_mean_s"] + p * b2["latency_mean_s"],
        })
    b3_df = pd.DataFrame(b3_rows)

    # OOF probabilities for R2 and R3
    probs_r2 = _oof_probs(rows, lambda: TfidfRouter(random_state=42))
    probs_r3_mlp = _oof_probs(
        rows,
        lambda: EmbeddingRouter(
            head="mlp",
            calibration="sigmoid",
            embedding_cache=q_to_emb,
            random_state=42,
        ),
    )
    probs_r3_knn = _oof_probs(
        rows,
        lambda: EmbeddingRouter(
            head="knn",
            n_neighbors=20,
            embedding_cache=q_to_emb,
            random_state=42,
        ),
    )

    thresholds = [round(i * 0.05, 2) for i in range(21)]
    lambdas = [round(i * 0.05, 2) for i in range(21)] + [1.25, 1.5, 2.0]

    curves: dict[str, pd.DataFrame] = {
        "R2_tfidf_binary": _sweep_prob_matrix(rows, probs_r2, thresholds),
        "R3_bge_mlp_sigmoid": _sweep_prob_matrix(rows, probs_r3_mlp, thresholds),
        "R3_bge_knn20": _sweep_prob_matrix(rows, probs_r3_knn, thresholds),
        "R6_cascade_pure_r3mlp": sweep_cascade_thresholds(
            rows, p_local=probs_r3_mlp[:, 0], p_flash=probs_r3_mlp[:, 1], thresholds=thresholds, tau_skip_local=0.0
        ),
        "R6_cascade_hybrid_r3mlp": sweep_cascade_thresholds(
            rows, p_local=probs_r3_mlp[:, 0], p_flash=probs_r3_mlp[:, 1], thresholds=thresholds, tau_skip_local=0.35
        ),
        "R7_cost_aware_r3mlp": _sweep_r7_lambda(rows, probs_r3_mlp, tier_costs, lambdas),
        "R7_cost_aware_r2": _sweep_r7_lambda(rows, probs_r2, tier_costs, lambdas),
    }

    target_95_b2 = 0.95 * b2["accuracy"]
    budget_30_b2_per_1k = 0.30 * b2["cost_mean_usd"] * 1000.0

    summary_rows = []
    b3_apgr = compute_pareto_metrics(b3_df, baselines)["apgr"]
    for name, df in curves.items():
        df.to_csv(args.out_dir / f"sweep_{name}.csv", index=False)
        pm = compute_pareto_metrics(df, baselines)
        c95 = select_threshold_for_target_accuracy(df, target_95_b2)
        cb30 = select_threshold_under_budget(df, budget_30_b2_per_1k)
        summary_rows.append({
            "router": name,
            "apgr": pm["apgr"],
            "beats_b3_random": bool(pm["apgr"] is not None and b3_apgr is not None and pm["apgr"] > b3_apgr),
            "cpt_50": pm["cpt_50"],
            "cpt_80": pm["cpt_80"],
            "acc_at_30pct_b2": pm["acc_at_30pct_b2_cost"],
            "r7_min_cost_at_95pct_b2_acc_tau": c95["threshold"],
            "r7_min_cost_at_95pct_b2_cost_frac": (
                c95["cost_mean_usd"] / b2["cost_mean_usd"] if c95["feasible"] else None
            ),
            "r7_max_acc_under_30pct_b2_tau": cb30["threshold"],
            "r7_max_acc_under_30pct_b2_acc": cb30["accuracy"],
            "latency_mean_s_at_tau05": (
                float(df.loc[(df["threshold"] - 0.5).abs().idxmin(), "latency_mean_s"])
                if "latency_mean_s" in df.columns
                else None
            ),
        })

    summary_df = pd.DataFrame(summary_rows).sort_values("apgr", ascending=False)
    summary_df.to_csv(args.out_dir / "r6_r7_summary_table.csv", index=False)

    plot_cost_accuracy_pareto(
        {
            "R2_tfidf_binary": curves["R2_tfidf_binary"],
            "R3_bge_mlp_sigmoid": curves["R3_bge_mlp_sigmoid"],
            "R6_cascade_hybrid": curves["R6_cascade_hybrid_r3mlp"],
            "R7_cost_aware_r3mlp": curves["R7_cost_aware_r3mlp"],
        },
        baselines,
        args.out_dir / "pareto_r2_r3_r6_r7_train438.png",
        title="Cost–Accuracy Pareto (R2, R3, R6 Hybrid Cascade, R7 Cost-Aware) — Train438 OOF",
    )
    plot_latency_accuracy_pareto(
        {
            "R3_bge_mlp_sigmoid": curves["R3_bge_mlp_sigmoid"],
            "R6_cascade_pure": curves["R6_cascade_pure_r3mlp"],
            "R6_cascade_hybrid": curves["R6_cascade_hybrid_r3mlp"],
            "R7_cost_aware_r3mlp": curves["R7_cost_aware_r3mlp"],
        },
        baselines,
        args.out_dir / "latency_r3_r6_r7_train438.png",
        title="Latency–Accuracy Trade-off (Predictive vs Pure/Hybrid Cascade) — Train438 OOF",
    )

    y_local = np.array([int(bool(r["correct_local"])) for r in rows])
    out = {
        "task_id": "ROUTER-06-07/R6-CASCADE-AND-R7-COST-AWARE-DIAGNOSTIC",
        "diagnostic_only": True,
        "cost_basis": "modeled_non_billed",
        "inputs": meta,
        "b3_random_apgr": b3_apgr,
        "target_95pct_b2_accuracy": target_95_b2,
        "budget_30pct_b2_per_1k_usd": budget_30_b2_per_1k,
        "local_auc": {
            "R2_tfidf_binary": float(roc_auc_score(y_local, probs_r2[:, 0])),
            "R3_bge_mlp_sigmoid": float(roc_auc_score(y_local, probs_r3_mlp[:, 0])),
            "R3_bge_knn20": float(roc_auc_score(y_local, probs_r3_knn[:, 0])),
        },
        "baselines": baselines,
        "routers": summary_rows,
    }
    (args.out_dir / "r6_r7_diagnostic_summary.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(summary_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
