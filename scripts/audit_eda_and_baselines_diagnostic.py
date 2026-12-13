"""Diagnostic EDA routing, non-monotonicity, and B0-B3/Oracle baseline audit on train labels.

Strictly offline, read-only on inputs, and restricted to split='train' (0 val/test).
All USD values are modeled_non_billed estimates; billed API/hardware costs are unknown.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

TIERS = ("local", "flash", "pro")
SOURCES = ("vimathqa", "vigsm8k", "vnhsge", "math_vi")
LABELS = (0, 1, 2, 3)


def _sha256_file(path: Path) -> str:
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _finite_or_none(val: Any) -> float | None:
    if val is None or isinstance(val, (bool, np.bool_)):
        return None
    try:
        x = float(val)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def load_assigned_train_frame(
    labels_path: Path,
    dataset_path: Path,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load assigned train labels joined with dataset question text and MATH level."""
    ds_by_id: dict[str, dict[str, Any]] = {}
    with dataset_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            ds_by_id[str(rec["id"])] = rec

    rows: list[dict[str, Any]] = []
    skipped_non_train = 0
    skipped_non_assigned = 0
    with labels_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("split") != "train":
                skipped_non_train += 1
                continue
            if rec.get("label_status") != "assigned":
                skipped_non_assigned += 1
                continue
            qid = str(rec["id"])
            ds = ds_by_id.get(qid, {})
            question = str(ds.get("question") or "")
            rec_out = dict(rec)
            rec_out["question"] = question
            rec_out["question_chars"] = len(question)
            rec_out["question_words"] = len(question.split())
            rec_out["level"] = ds.get("level")
            rows.append(rec_out)

    df = pd.DataFrame(rows)
    meta = {
        "labels_path": str(labels_path),
        "labels_sha256": _sha256_file(labels_path),
        "dataset_path": str(dataset_path),
        "dataset_sha256": _sha256_file(dataset_path),
        "train_assigned_rows": int(len(df)),
        "train_groups": int(df["group_id"].nunique()) if not df.empty else 0,
        "val_rows_loaded": 0,
        "test_rows_loaded": 0,
        "skipped_non_train_rows": skipped_non_train,
        "skipped_non_assigned_train_rows": skipped_non_assigned,
    }
    return df, meta


def compute_non_monotonicity(df: pd.DataFrame) -> dict[str, Any]:
    """Compute non-monotonicity rates (weak tier correct while stronger tier wrong)."""
    n = len(df)
    if n == 0:
        return {"n_rows": 0, "overall": {}, "by_source": []}

    c_loc = df["correct_local"].astype(bool)
    c_fla = df["correct_flash"].astype(bool)
    c_pro = df["correct_pro"].astype(bool)

    loc_ok_pro_no = c_loc & (~c_pro)
    loc_ok_fla_no = c_loc & (~c_fla)
    fla_ok_pro_no = c_fla & (~c_pro)

    by_source = []
    for src in SOURCES:
        sub = df[df["source"] == src]
        if sub.empty:
            continue
        sl = sub["correct_local"].astype(bool)
        sf = sub["correct_flash"].astype(bool)
        sp = sub["correct_pro"].astype(bool)
        by_source.append({
            "source": src,
            "n_rows": int(len(sub)),
            "local_ok_pro_wrong": int((sl & ~sp).sum()),
            "local_ok_pro_wrong_rate": float((sl & ~sp).mean()),
            "local_ok_flash_wrong": int((sl & ~sf).sum()),
            "local_ok_flash_wrong_rate": float((sl & ~sf).mean()),
            "flash_ok_pro_wrong": int((sf & ~sp).sum()),
            "flash_ok_pro_wrong_rate": float((sf & ~sp).mean()),
        })

    return {
        "n_rows": int(n),
        "overall": {
            "local_ok_pro_wrong": int(loc_ok_pro_no.sum()),
            "local_ok_pro_wrong_rate": float(loc_ok_pro_no.mean()),
            "local_ok_pro_wrong_ids": df.loc[loc_ok_pro_no, "id"].astype(str).tolist(),
            "local_ok_flash_wrong": int(loc_ok_fla_no.sum()),
            "local_ok_flash_wrong_rate": float(loc_ok_fla_no.mean()),
            "flash_ok_pro_wrong": int(fla_ok_pro_no.sum()),
            "flash_ok_pro_wrong_rate": float(fla_ok_pro_no.mean()),
        },
        "by_source": by_source,
    }


def compute_tier_by_source(df: pd.DataFrame) -> pd.DataFrame:
    """Accuracy, modeled cost, and latency per tier and source (+ overall)."""
    records = []
    groups = [(src, df[df["source"] == src]) for src in SOURCES if (df["source"] == src).any()]
    groups.append(("ALL", df))
    for src, sub in groups:
        for tier in TIERS:
            corr = sub[f"correct_{tier}"].astype(bool)
            costs = pd.to_numeric(sub[f"cost_usd_{tier}"], errors="coerce").dropna()
            lats = pd.to_numeric(sub[f"latency_s_{tier}"], errors="coerce").dropna()
            records.append({
                "source": src,
                "tier": tier,
                "n_rows": int(len(sub)),
                "correct_count": int(corr.sum()),
                "accuracy": float(corr.mean()) if len(sub) else None,
                "cost_total_usd": float(costs.sum()) if len(costs) == len(sub) else None,
                "cost_mean_usd": float(costs.mean()) if len(costs) else None,
                "latency_mean_s": float(lats.mean()) if len(lats) else None,
                "latency_p50_s": float(lats.median()) if len(lats) else None,
                "latency_p95_s": float(lats.quantile(0.95)) if len(lats) else None,
            })
    return pd.DataFrame(records)


def compute_label_by_source(df: pd.DataFrame) -> pd.DataFrame:
    """Label 0/1/2/3 distribution per source (+ overall)."""
    records = []
    groups = [(src, df[df["source"] == src]) for src in SOURCES if (df["source"] == src).any()]
    groups.append(("ALL", df))
    for src, sub in groups:
        n = len(sub)
        row: dict[str, Any] = {"source": src, "n_rows": int(n)}
        for lbl in LABELS:
            cnt = int((sub["label"] == lbl).sum())
            row[f"label_{lbl}_count"] = cnt
            row[f"label_{lbl}_pct"] = float(cnt / n) if n else None
        records.append(row)
    return pd.DataFrame(records)


def compute_length_and_level_tables(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Question length by label and MATH level vs label."""
    len_rows = []
    for lbl in LABELS:
        sub = df[df["label"] == lbl]
        if sub.empty:
            len_rows.append({
                "label": lbl,
                "n_rows": 0,
                "chars_mean": None,
                "chars_p50": None,
                "chars_p95": None,
                "words_mean": None,
                "words_p50": None,
            })
        else:
            len_rows.append({
                "label": lbl,
                "n_rows": int(len(sub)),
                "chars_mean": float(sub["question_chars"].mean()),
                "chars_p50": float(sub["question_chars"].median()),
                "chars_p95": float(sub["question_chars"].quantile(0.95)),
                "words_mean": float(sub["question_words"].mean()),
                "words_p50": float(sub["question_words"].median()),
            })
    length_df = pd.DataFrame(len_rows)

    math_sub = df[df["source"] == "math_vi"].copy()
    lvl_rows = []
    for lvl in sorted(math_sub["level"].dropna().unique()):
        sub = math_sub[math_sub["level"] == lvl]
        n = len(sub)
        row: dict[str, Any] = {"math_level": int(lvl), "n_rows": int(n)}
        for lbl in LABELS:
            cnt = int((sub["label"] == lbl).sum())
            row[f"label_{lbl}_count"] = cnt
            row[f"label_{lbl}_pct"] = float(cnt / n) if n else None
        lvl_rows.append(row)
    level_df = pd.DataFrame(lvl_rows)
    return length_df, level_df


def compute_tokens_by_tier(df: pd.DataFrame) -> pd.DataFrame:
    """Output tokens and thinking tokens distribution per tier (nulls excluded, never 0)."""
    rows = []
    for tier in TIERS:
        out_col = pd.to_numeric(df[f"output_tokens_{tier}"], errors="coerce")
        thk_col = pd.to_numeric(df[f"thinking_tokens_{tier}"], errors="coerce")
        out_valid = out_col.dropna()
        thk_valid = thk_col.dropna()
        rows.append({
            "tier": tier,
            "n_rows": int(len(df)),
            "output_tokens_observed": int(len(out_valid)),
            "output_tokens_missing": int(out_col.isna().sum()),
            "output_tokens_mean": float(out_valid.mean()) if len(out_valid) else None,
            "output_tokens_p50": float(out_valid.median()) if len(out_valid) else None,
            "output_tokens_p95": float(out_valid.quantile(0.95)) if len(out_valid) else None,
            "output_tokens_max": float(out_valid.max()) if len(out_valid) else None,
            "thinking_tokens_observed": int(len(thk_valid)),
            "thinking_tokens_missing": int(thk_col.isna().sum()),
            "thinking_tokens_mean": float(thk_valid.mean()) if len(thk_valid) else None,
            "thinking_tokens_p50": float(thk_valid.median()) if len(thk_valid) else None,
            "thinking_tokens_p95": float(thk_valid.quantile(0.95)) if len(thk_valid) else None,
            "thinking_tokens_max": float(thk_valid.max()) if len(thk_valid) else None,
        })
    return pd.DataFrame(rows)


def compute_baselines_b0_b3_oracle(
    df: pd.DataFrame,
    seed: int = 42,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Compute B0, B1, B2, B3 (random local->Pro, expected & realized), and B* Oracle.

    Per week02 spec: Oracle selects cheapest correct tier (local -> flash -> pro),
    and falls back to local when all 3 tiers are wrong (label == 3).
    """
    n = len(df)
    if n == 0:
        return pd.DataFrame(), {}

    def _fixed_policy(name: str, tier: str) -> dict[str, Any]:
        corr = df[f"correct_{tier}"].astype(bool)
        costs = pd.to_numeric(df[f"cost_usd_{tier}"], errors="coerce")
        lats = pd.to_numeric(df[f"latency_s_{tier}"], errors="coerce")
        return {
            "policy": name,
            "requested_pro_share": 1.0 if tier == "pro" else 0.0,
            "realized_pro_share": 1.0 if tier == "pro" else 0.0,
            "n_rows": int(n),
            "correct_count": int(corr.sum()),
            "accuracy": float(corr.mean()),
            "cost_total_usd": float(costs.sum()),
            "cost_mean_usd": float(costs.mean()),
            "latency_mean_s": float(lats.mean()),
            "latency_p50_s": float(lats.median()),
            "latency_p95_s": float(lats.quantile(0.95)),
        }

    b0 = _fixed_policy("B0_local", "local")
    b1 = _fixed_policy("B1_flash", "flash")
    b2 = _fixed_policy("B2_pro", "pro")

    # B* Oracle: cheapest correct tier; if all 3 wrong -> fallback local
    oracle_correct = 0
    oracle_costs = []
    oracle_lats = []
    oracle_tiers = {"local": 0, "flash": 0, "pro": 0}
    for rec in df.to_dict("records"):
        if bool(rec["correct_local"]):
            chosen = "local"
            oracle_correct += 1
        elif bool(rec["correct_flash"]):
            chosen = "flash"
            oracle_correct += 1
        elif bool(rec["correct_pro"]):
            chosen = "pro"
            oracle_correct += 1
        else:
            chosen = "local"
        oracle_tiers[chosen] += 1
        oracle_costs.append(float(rec[f"cost_usd_{chosen}"]))
        oracle_lats.append(float(rec[f"latency_s_{chosen}"]))

    oracle = {
        "policy": "B_star_Oracle_tier_order",
        "requested_pro_share": None,
        "realized_pro_share": float(oracle_tiers["pro"] / n),
        "n_rows": int(n),
        "correct_count": int(oracle_correct),
        "accuracy": float(oracle_correct / n),
        "cost_total_usd": float(sum(oracle_costs)),
        "cost_mean_usd": float(np.mean(oracle_costs)),
        "latency_mean_s": float(np.mean(oracle_lats)),
        "latency_p50_s": float(np.median(oracle_lats)),
        "latency_p95_s": float(np.quantile(oracle_lats, 0.95)),
    }

    rows = [b0, b1, b2, oracle]

    # B3 random local -> Pro for p in 0.0, 0.1, ..., 1.0
    rng = np.random.default_rng(seed)
    c_loc = df["correct_local"].astype(bool).to_numpy()
    c_pro = df["correct_pro"].astype(bool).to_numpy()
    cost_loc = pd.to_numeric(df["cost_usd_local"], errors="coerce").to_numpy()
    cost_pro = pd.to_numeric(df["cost_usd_pro"], errors="coerce").to_numpy()
    lat_loc = pd.to_numeric(df["latency_s_local"], errors="coerce").to_numpy()
    lat_pro = pd.to_numeric(df["latency_s_pro"], errors="coerce").to_numpy()

    for step in range(0, 11):
        p = round(step * 0.1, 1)
        # Expected linear mixture
        rows.append({
            "policy": f"B3_expected_p{int(round(p * 100)):03d}",
            "requested_pro_share": p,
            "realized_pro_share": p,
            "n_rows": int(n),
            "correct_count": None,
            "accuracy": float((1.0 - p) * b0["accuracy"] + p * b2["accuracy"]),
            "cost_total_usd": float((1.0 - p) * b0["cost_total_usd"] + p * b2["cost_total_usd"]),
            "cost_mean_usd": float((1.0 - p) * b0["cost_mean_usd"] + p * b2["cost_mean_usd"]),
            "latency_mean_s": float((1.0 - p) * b0["latency_mean_s"] + p * b2["latency_mean_s"]),
            "latency_p50_s": None,
            "latency_p95_s": None,
        })
        # Finite-sample realization
        if p <= 0.0:
            use_pro = np.zeros(n, dtype=bool)
        elif p >= 1.0:
            use_pro = np.ones(n, dtype=bool)
        else:
            use_pro = rng.random(n) < p
        r_corr = np.where(use_pro, c_pro, c_loc)
        r_cost = np.where(use_pro, cost_pro, cost_loc)
        r_lat = np.where(use_pro, lat_pro, lat_loc)
        rows.append({
            "policy": f"B3_realized_p{int(round(p * 100)):03d}",
            "requested_pro_share": p,
            "realized_pro_share": float(use_pro.mean()),
            "n_rows": int(n),
            "correct_count": int(r_corr.sum()),
            "accuracy": float(r_corr.mean()),
            "cost_total_usd": float(r_cost.sum()),
            "cost_mean_usd": float(r_cost.mean()),
            "latency_mean_s": float(r_lat.mean()),
            "latency_p50_s": float(np.median(r_lat)),
            "latency_p95_s": float(np.quantile(r_lat, 0.95)),
        })

    b2_cost = b2["cost_total_usd"]
    oracle_cost = oracle["cost_total_usd"]
    summary = {
        "B0_local": b0,
        "B1_flash": b1,
        "B2_pro": b2,
        "B_star_Oracle_tier_order": oracle,
        "oracle_tier_counts": oracle_tiers,
        "b2_vs_oracle_cost_savings_pct": (
            float(1.0 - oracle_cost / b2_cost) if b2_cost > 0 else None
        ),
        "b2_vs_oracle_accuracy_diff": float(oracle["accuracy"] - b2["accuracy"]),
    }
    return pd.DataFrame(rows), summary


def _plot_tier_by_source(tier_df: pd.DataFrame, out_path: Path) -> None:
    sub = tier_df[tier_df["source"] != "ALL"]
    sources = [s for s in SOURCES if s in set(sub["source"])]
    x = np.arange(len(sources))
    width = 0.25
    colors = {"local": "#4c78a8", "flash": "#f58518", "pro": "#e45756"}

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), dpi=150)
    for idx, tier in enumerate(TIERS):
        vals = [
            float(sub[(sub["source"] == s) & (sub["tier"] == tier)]["accuracy"].iloc[0])
            for s in sources
        ]
        axes[0].bar(x + (idx - 1) * width, vals, width, label=tier, color=colors[tier])
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(sources)
    axes[0].set_ylim(0, 1.08)
    axes[0].set_ylabel("Accuracy")
    axes[0].set_title("Accuracy by Tier & Source (Train Diagnostic)")
    axes[0].grid(axis="y", linestyle="--", alpha=0.35)
    axes[0].legend()

    for idx, tier in enumerate(TIERS):
        vals = [
            float(sub[(sub["source"] == s) & (sub["tier"] == tier)]["latency_p50_s"].iloc[0])
            for s in sources
        ]
        axes[1].bar(x + (idx - 1) * width, vals, width, label=tier, color=colors[tier])
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(sources)
    axes[1].set_ylabel("Observed p50 Latency (s)")
    axes[1].set_title("p50 Latency by Tier & Source (Train Diagnostic)")
    axes[1].grid(axis="y", linestyle="--", alpha=0.35)
    axes[1].legend()

    fig.tight_layout()
    fig.savefig(out_path, format="png", dpi=150)
    plt.close(fig)


def _plot_label_by_source(label_df: pd.DataFrame, out_path: Path) -> None:
    sub = label_df[label_df["source"] != "ALL"]
    sources = sub["source"].tolist()
    colors = ["#2563eb", "#f59e0b", "#ef4444", "#6b7280"]
    names = ["Label 0 (Local)", "Label 1 (Flash)", "Label 2 (Pro)", "Label 3 (None)"]

    fig, ax = plt.subplots(figsize=(8.8, 4.8), dpi=150)
    bottom = np.zeros(len(sources))
    for i, lbl in enumerate(LABELS):
        vals = sub[f"label_{lbl}_pct"].fillna(0.0).to_numpy() * 100.0
        ax.bar(sources, vals, bottom=bottom, label=names[i], color=colors[i])
        bottom += vals
    ax.set_ylabel("Share (%)")
    ax.set_ylim(0, 105)
    ax.set_title("Routing Label Distribution by Source (Train Diagnostic)")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(out_path, format="png", dpi=150)
    plt.close(fig)


def _plot_tokens_by_tier(tokens_df: pd.DataFrame, out_path: Path) -> None:
    tiers = tokens_df["tier"].tolist()
    x = np.arange(len(tiers))
    width = 0.35
    out_mean = tokens_df["output_tokens_mean"].fillna(0.0).to_numpy()
    thk_mean = tokens_df["thinking_tokens_mean"].fillna(0.0).to_numpy()

    fig, ax = plt.subplots(figsize=(8.2, 4.6), dpi=150)
    ax.bar(x - width / 2, out_mean, width, label="Visible Output Tokens (mean)", color="#2563eb")
    ax.bar(x + width / 2, thk_mean, width, label="Thinking/Reasoning Tokens (mean, where observed)", color="#7c3aed")
    ax.set_xticks(x)
    ax.set_xticklabels(tiers)
    ax.set_ylabel("Tokens / Question")
    ax.set_title("Visible Output vs Thinking Tokens by Tier (Train Diagnostic)")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, format="png", dpi=150)
    plt.close(fig)


def _plot_pareto_baselines(baselines_df: pd.DataFrame, out_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8.8, 5.2), dpi=150)
    exp_df = baselines_df[baselines_df["policy"].str.startswith("B3_expected_")].sort_values("requested_pro_share")
    real_df = baselines_df[baselines_df["policy"].str.startswith("B3_realized_")].sort_values("requested_pro_share")

    ax.plot(
        exp_df["cost_total_usd"],
        exp_df["accuracy"],
        linestyle="--",
        color="#6b7280",
        linewidth=1.5,
        label="B3 Random (Expected linear)",
    )
    ax.plot(
        real_df["cost_total_usd"],
        real_df["accuracy"],
        marker="o",
        markersize=4.5,
        color="#059669",
        linewidth=1.4,
        alpha=0.85,
        label="B3 Random (Realized, seed=42)",
    )

    styles = {
        "B0_local": ("s", "#4c78a8", 95),
        "B1_flash": ("^", "#f58518", 100),
        "B2_pro": ("D", "#e45756", 95),
        "B_star_Oracle_tier_order": ("*", "#eab308", 230),
    }
    for policy, (marker, color, size) in styles.items():
        sub = baselines_df[baselines_df["policy"] == policy]
        if sub.empty:
            continue
        x_val = float(sub["cost_total_usd"].iloc[0])
        y_val = float(sub["accuracy"].iloc[0])
        ax.scatter([x_val], [y_val], marker=marker, color=color, s=size, zorder=6, label=policy)
        ax.annotate(
            policy,
            (x_val, y_val),
            textcoords="offset points",
            xytext=(6, -12 if policy == "B2_pro" else 6),
            fontsize=8.5,
        )

    ax.set_xlabel("Modeled Cost Total (USD, non-billed) — Train Diagnostic")
    ax.set_ylabel("Accuracy")
    ax.set_ylim(0.0, 1.05)
    ax.set_title("Baselines B0–B3 & B* Oracle — Train Diagnostic (0 val/test)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="lower right", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(out_path, format="png", dpi=150)
    plt.close(fig)


def run_audit(
    labels_path: Path,
    dataset_path: Path,
    out_dir: Path,
    seed: int = 42,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    df, meta = load_assigned_train_frame(labels_path, dataset_path)

    non_mono = compute_non_monotonicity(df)
    tier_df = compute_tier_by_source(df)
    label_df = compute_label_by_source(df)
    length_df, level_df = compute_length_and_level_tables(df)
    tokens_df = compute_tokens_by_tier(df)
    baselines_df, baseline_summary = compute_baselines_b0_b3_oracle(df, seed=seed)

    tier_df.to_csv(out_dir / "tier_by_source.csv", index=False)
    label_df.to_csv(out_dir / "label_by_source.csv", index=False)
    length_df.to_csv(out_dir / "length_by_label.csv", index=False)
    level_df.to_csv(out_dir / "math_level_by_label.csv", index=False)
    tokens_df.to_csv(out_dir / "tokens_by_tier.csv", index=False)
    baselines_df.to_csv(out_dir / "baselines_b0_b3_oracle.csv", index=False)

    _plot_tier_by_source(tier_df, out_dir / "eda_tier_by_source.png")
    _plot_label_by_source(label_df, out_dir / "eda_label_by_source.png")
    _plot_tokens_by_tier(tokens_df, out_dir / "eda_tokens_by_tier.png")
    _plot_pareto_baselines(baselines_df, out_dir / "pareto_baselines_diagnostic.png")

    # Qualitative sample packet (not_reviewed, up to 10/label, seed=42)
    qual_rows = []
    for lbl in LABELS:
        sub = df[df["label"] == lbl].sort_values("id")
        if len(sub) > 10:
            sub = sub.sample(n=10, random_state=seed).sort_values("id")
        for rec in sub.to_dict("records"):
            qual_rows.append({
                "id": str(rec["id"]),
                "source": rec["source"],
                "split": rec["split"],
                "label": int(rec["label"]),
                "math_level": _finite_or_none(rec.get("level")),
                "question_chars": int(rec["question_chars"]),
                "question_content_sha256": rec.get("question_content_sha256"),
                "review_status": "not_reviewed",
            })
    qual_path = out_dir / "qualitative_sample_not_reviewed.jsonl"
    with qual_path.open("w", encoding="utf-8") as f:
        for row in qual_rows:
            f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")

    summary = {
        "task_id": "EDA-01-ROUTING/TRAIN-DIAGNOSTIC-AND-BASELINES",
        "diagnostic_only": True,
        "cost_basis": "modeled_non_billed",
        "cost_note": "Modeled non-billed USD estimates; billed API/hardware costs are unknown.",
        "seed": seed,
        "inputs": meta,
        "non_monotonicity": non_mono,
        "baselines_summary": baseline_summary,
        "qualitative_sample_counts": {
            str(lbl): int(sum(1 for r in qual_rows if r["label"] == lbl)) for lbl in LABELS
        },
        "artifacts": {
            "tier_by_source_csv": str(out_dir / "tier_by_source.csv"),
            "label_by_source_csv": str(out_dir / "label_by_source.csv"),
            "length_by_label_csv": str(out_dir / "length_by_label.csv"),
            "math_level_by_label_csv": str(out_dir / "math_level_by_label.csv"),
            "tokens_by_tier_csv": str(out_dir / "tokens_by_tier.csv"),
            "baselines_csv": str(out_dir / "baselines_b0_b3_oracle.csv"),
            "qualitative_sample_jsonl": str(qual_path),
            "eda_tier_by_source_png": str(out_dir / "eda_tier_by_source.png"),
            "eda_label_by_source_png": str(out_dir / "eda_label_by_source.png"),
            "eda_tokens_by_tier_png": str(out_dir / "eda_tokens_by_tier.png"),
            "pareto_baselines_png": str(out_dir / "pareto_baselines_diagnostic.png"),
        },
    }
    summary_path = out_dir / "eda_baselines_summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    summary = run_audit(args.labels, args.dataset, args.out_dir, seed=args.seed)
    print(json.dumps({
        "status": "OK",
        "train_assigned_rows": summary["inputs"]["train_assigned_rows"],
        "val_rows_loaded": summary["inputs"]["val_rows_loaded"],
        "test_rows_loaded": summary["inputs"]["test_rows_loaded"],
        "local_ok_pro_wrong": summary["non_monotonicity"]["overall"]["local_ok_pro_wrong"],
        "b2_vs_oracle_cost_savings_pct": summary["baselines_summary"]["b2_vs_oracle_cost_savings_pct"],
        "out_dir": str(args.out_dir),
    }, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
