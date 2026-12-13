"""Train-only 5-fold GroupKFold OOF comparison of R2 TfidfRouter binary vs multiclass."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from eval.plots import (
    compute_oracle_baseline,
    compute_pareto_metrics,
    plot_cost_accuracy_pareto,
)
from src.routers.base import validate_threshold
from src.routers.tfidf import TfidfRouter

TIERS = ("local", "flash", "pro")
TARGET_COLUMNS = tuple(f"correct_{tier}" for tier in TIERS)
DEFAULT_LABELS_JSONL = Path(
    "data/responses/resumable-labels-v1/snapshots/"
    "be6cecaa17f440ca862282d0bcea1e0d/labels.jsonl"
)
DEFAULT_DATASET_JSONL = Path(
    "data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl"
)
DEFAULT_OUT_DIR = Path(
    "data/processed/audits/2026-12-10/r2-mode-comparison-train344"
)
SWEEP_THRESHOLDS = tuple(round(0.05 * i, 2) for i in range(1, 20))


def _sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(resolved)


def _coerce_binary(value: Any, column: str, row_id: str) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value in (0, 1):
        return bool(int(value))
    raise ValueError(f"Non-binary value in {column} for id={row_id}: {value!r}")


def _coerce_cost(value: Any) -> float:
    if value is None:
        return float("nan")
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return numeric if np.isfinite(numeric) else float("nan")


def _canonical_label(correct_local: bool, correct_flash: bool, correct_pro: bool) -> int:
    if correct_local:
        return 0
    if correct_flash:
        return 1
    if correct_pro:
        return 2
    return 3


def _load_train_assigned(labels_path: Path, dataset_path: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    if not labels_path.is_file():
        raise FileNotFoundError(f"Labels JSONL not found: {labels_path}")
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Dataset JSONL not found: {dataset_path}")

    assigned_rows: dict[str, dict[str, Any]] = {}
    total_label_rows = 0
    skipped_non_train = 0
    skipped_unassigned_train = 0
    skipped_null_label_train = 0
    dataset_versions: set[str] = set()
    dataset_sha256s: set[str] = set()

    with labels_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            total_label_rows += 1
            split = record.get("split")
            if split != "train":
                skipped_non_train += 1
                continue
            if record.get("label_status") != "assigned":
                skipped_unassigned_train += 1
                continue
            if record.get("label") is None:
                skipped_null_label_train += 1
                continue
            row_id = str(record["id"])
            if row_id in assigned_rows:
                raise ValueError(f"Duplicate assigned train id in labels JSONL: {row_id}")
            if record.get("dataset_version"):
                dataset_versions.add(str(record["dataset_version"]))
            if record.get("dataset_sha256"):
                dataset_sha256s.add(str(record["dataset_sha256"]))
            assigned_rows[row_id] = record

    if not assigned_rows:
        raise ValueError("No assigned train rows with non-null label found in labels JSONL")

    questions_by_id: dict[str, dict[str, Any]] = {}
    with dataset_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("split") != "train":
                continue
            row_id = str(record["id"])
            if row_id not in assigned_rows:
                continue
            if row_id in questions_by_id:
                raise ValueError(f"Duplicate train id in dataset JSONL: {row_id}")
            questions_by_id[row_id] = record

    missing_ids = sorted(set(assigned_rows) - set(questions_by_id))
    if missing_ids:
        raise ValueError(
            f"Assigned train IDs missing from train split of dataset JSONL: {missing_ids[:5]}"
        )

    joined = []
    for row_id in sorted(assigned_rows):
        label_rec = assigned_rows[row_id]
        data_rec = questions_by_id[row_id]

        if data_rec.get("split") != "train" or label_rec.get("split") != "train":
            raise ValueError(f"Non-train row leaked into join for id={row_id}")
        if str(data_rec.get("group_id")) != str(label_rec.get("group_id")):
            raise ValueError(f"group_id mismatch for id={row_id}")
        if str(data_rec.get("source")) != str(label_rec.get("source")):
            raise ValueError(f"source mismatch for id={row_id}")
        if str(data_rec.get("content_sha256")) != str(label_rec.get("question_content_sha256")):
            raise ValueError(f"question_content_sha256 mismatch for id={row_id}")

        question = data_rec.get("question")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Empty or non-string question for id={row_id}")

        correct_local = _coerce_binary(label_rec.get("correct_local"), "correct_local", row_id)
        correct_flash = _coerce_binary(label_rec.get("correct_flash"), "correct_flash", row_id)
        correct_pro = _coerce_binary(label_rec.get("correct_pro"), "correct_pro", row_id)
        expected_label = _canonical_label(correct_local, correct_flash, correct_pro)
        raw_label = label_rec.get("label")
        if isinstance(raw_label, bool) or not isinstance(raw_label, int) or raw_label != expected_label:
            raise ValueError(
                f"Label mismatch for id={row_id}: labels.jsonl has {raw_label!r}, "
                f"canonical derivation gives {expected_label}"
            )

        row: dict[str, Any] = {
            "id": row_id,
            "source": str(label_rec["source"]),
            "split": "train",
            "group_id": str(label_rec["group_id"]),
            "label_status": str(label_rec["label_status"]),
            "label": expected_label,
            "question_content_sha256": str(label_rec["question_content_sha256"]),
            "question": question,
            "correct_local": correct_local,
            "correct_flash": correct_flash,
            "correct_pro": correct_pro,
        }
        for tier in TIERS:
            row[f"cost_usd_{tier}"] = _coerce_cost(label_rec.get(f"cost_usd_{tier}"))
            row[f"latency_s_{tier}"] = _coerce_cost(label_rec.get(f"latency_s_{tier}"))
        joined.append(row)

    frame = pd.DataFrame(joined)
    if not frame["split"].eq("train").all():
        raise ValueError("Train-only enforcement failed")
    if not frame["label_status"].eq("assigned").all():
        raise ValueError("Assigned-only enforcement failed")
    if frame["label"].isna().any():
        raise ValueError("Non-null label enforcement failed")

    meta = {
        "total_label_rows_scanned": total_label_rows,
        "skipped_non_train_rows": skipped_non_train,
        "skipped_unassigned_train_rows": skipped_unassigned_train,
        "skipped_null_label_train_rows": skipped_null_label_train,
        "val_rows_loaded": 0,
        "test_rows_loaded": 0,
        "dataset_versions": sorted(dataset_versions),
        "dataset_sha256_in_labels": sorted(dataset_sha256s),
    }
    return frame, meta


def _dispatch(scores: np.ndarray, threshold: float) -> np.ndarray:
    scores = np.asarray(scores, dtype=float)
    selected = []
    for row in scores:
        eligible = np.flatnonzero(row >= threshold)
        selected.append(int(eligible[0]) if len(eligible) else 2)
    return np.asarray(selected, dtype=int)


def _policy_metrics(frame: pd.DataFrame, selected: np.ndarray, policy: str) -> dict[str, Any]:
    selected = np.asarray(selected, dtype=int)
    correct = np.array(
        [bool(frame.iloc[i][f"correct_{TIERS[t]}"]) for i, t in enumerate(selected)],
        dtype=bool,
    )
    costs = np.array(
        [float(frame.iloc[i][f"cost_usd_{TIERS[t]}"]) for i, t in enumerate(selected)],
        dtype=float,
    )
    known_costs = costs[np.isfinite(costs)]
    cost_missing = int(len(costs) - len(known_costs))
    cost_total = float(known_costs.sum()) if cost_missing == 0 else None
    cost_mean = (cost_total / len(costs)) if (cost_total is not None and len(costs)) else None
    return {
        "policy": policy,
        "scope_rows": int(len(frame)),
        "correct_count": int(correct.sum()),
        "accuracy": float(correct.mean()) if len(correct) else None,
        "cost_total_usd": cost_total,
        "cost_mean_usd": cost_mean,
        "cost_missing": cost_missing,
        "cost_basis": "modeled_non_billed",
        "tier0_calls": int((selected == 0).sum()),
        "tier1_calls": int((selected == 1).sum()),
        "tier2_calls": int((selected == 2).sum()),
        "tier0_share": float((selected == 0).mean()) if len(selected) else None,
        "tier1_share": float((selected == 1).mean()) if len(selected) else None,
        "tier2_share": float((selected == 2).mean()) if len(selected) else None,
    }


def _tier_oof_metrics(frame: pd.DataFrame, oof_scores: np.ndarray, threshold: float) -> list[dict[str, Any]]:
    results = []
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
        results.append(
            {
                "tier": tier,
                "scope_rows": int(len(frame)),
                "target_correct": int(y_true.sum()),
                "target_incorrect": int((~y_true).sum()),
                "threshold": float(threshold),
                "positive_score_count": int(y_pred.sum()),
                "accuracy": float((y_pred == y_true).mean()),
                "brier_score": float(np.mean((y_score - y_true.astype(float)) ** 2)),
                "score_mean": float(np.mean(y_score)),
                "roc_auc": roc_auc,
            }
        )
    return results


def _build_sweep_df(frame: pd.DataFrame, oof_scores: np.ndarray, mode_label: str) -> pd.DataFrame:
    rows = []
    for tau in SWEEP_THRESHOLDS:
        selected = _dispatch(oof_scores, tau)
        row = _policy_metrics(frame, selected, f"R2_tfidf_{mode_label}_group_oof_tau_{tau:g}")
        row["threshold"] = float(tau)
        row["diagnostic_only"] = True
        rows.append(row)
    return pd.DataFrame(rows)[
        [
            "threshold",
            "policy",
            "scope_rows",
            "correct_count",
            "accuracy",
            "cost_total_usd",
            "cost_mean_usd",
            "cost_missing",
            "cost_basis",
            "tier0_calls",
            "tier1_calls",
            "tier2_calls",
            "tier0_share",
            "tier1_share",
            "tier2_share",
            "diagnostic_only",
        ]
    ]


def _delta_metric(multiclass_val: float | None, binary_val: float | None) -> float | None:
    if multiclass_val is None or binary_val is None:
        return None
    return float(multiclass_val - binary_val)


def run_comparison(
    labels_jsonl: Path,
    dataset_jsonl: Path,
    out_dir: Path,
    n_splits: int = 5,
    seed: int = 42,
    c_value: float = 1.0,
    class_weight: str | None = None,
    reference_threshold: float = 0.5,
) -> dict[str, Any]:
    reference_threshold = validate_threshold(reference_threshold)
    if n_splits < 2:
        raise ValueError("n_splits must be at least 2")
    if c_value <= 0 or not np.isfinite(c_value):
        raise ValueError("c_value must be a finite positive float")

    frame, load_meta = _load_train_assigned(labels_jsonl, dataset_jsonl)
    groups = frame["group_id"].to_numpy()
    unique_groups = int(frame["group_id"].nunique())
    if unique_groups < n_splits:
        raise ValueError(
            f"Need at least {n_splits} unique groups for GroupKFold, found {unique_groups}"
        )

    splitter = GroupKFold(n_splits=n_splits)
    binary_oof_scores = np.empty((len(frame), len(TIERS)), dtype=float)
    multiclass_oof_scores = np.empty((len(frame), len(TIERS)), dtype=float)
    fold_summaries = []

    fit_columns = ["question", *TARGET_COLUMNS]
    for fold, (train_idx, val_idx) in enumerate(splitter.split(frame, groups=groups), start=1):
        train_groups = set(frame.iloc[train_idx]["group_id"])
        val_groups = set(frame.iloc[val_idx]["group_id"])
        overlap = train_groups & val_groups
        if overlap:
            raise AssertionError(f"GroupKFold fold {fold} crossed {len(overlap)} group_id(s)")

        train_df = frame.iloc[train_idx][fit_columns].reset_index(drop=True)
        val_questions = frame.iloc[val_idx]["question"].tolist()

        binary_router = TfidfRouter(
            C=c_value, class_weight=class_weight, random_state=seed, mode="binary"
        ).fit(train_df)
        binary_oof_scores[val_idx] = binary_router.predict_proba(val_questions)

        multiclass_router = TfidfRouter(
            C=c_value, class_weight=class_weight, random_state=seed, mode="multiclass"
        ).fit(train_df)
        multiclass_oof_scores[val_idx] = multiclass_router.predict_proba(val_questions)

        fold_summaries.append(
            {
                "fold": fold,
                "train_rows": int(len(train_idx)),
                "oof_rows": int(len(val_idx)),
                "train_groups": int(len(train_groups)),
                "oof_groups": int(len(val_groups)),
                "cross_split_groups": 0,
            }
        )

    monotonic_ok = bool(
        np.all(multiclass_oof_scores[:, 0] <= multiclass_oof_scores[:, 1] + 1e-12)
        and np.all(multiclass_oof_scores[:, 1] <= multiclass_oof_scores[:, 2] + 1e-12)
    )
    if not monotonic_ok:
        raise AssertionError("Multiclass cumulative OOF probabilities violated monotonicity")

    baselines = {
        "B0_local": _policy_metrics(frame, np.full(len(frame), 0, dtype=int), "B0_local"),
        "B1_flash": _policy_metrics(frame, np.full(len(frame), 1, dtype=int), "B1_flash"),
        "B2_pro": _policy_metrics(frame, np.full(len(frame), 2, dtype=int), "B2_pro"),
        "Oracle": compute_oracle_baseline(frame),
    }

    binary_sweep_df = _build_sweep_df(frame, binary_oof_scores, "binary")
    multiclass_sweep_df = _build_sweep_df(frame, multiclass_oof_scores, "multiclass")

    binary_pareto = compute_pareto_metrics(binary_sweep_df, baselines)
    multiclass_pareto = compute_pareto_metrics(multiclass_sweep_df, baselines)

    pareto_delta = {
        metric: _delta_metric(multiclass_pareto.get(metric), binary_pareto.get(metric))
        for metric in ("apgr", "apgr_observed_span", "cpt_50", "cpt_80", "acc_at_30pct_b2_cost")
    }

    resolved_out = out_dir.resolve()
    resolved_out.mkdir(parents=True, exist_ok=True)
    binary_csv = resolved_out / "binary_sweep.csv"
    multiclass_csv = resolved_out / "multiclass_sweep.csv"
    plot_png = resolved_out / "cost_accuracy_binary_vs_multiclass.png"
    comparison_json = resolved_out / "comparison.json"

    binary_sweep_df.to_csv(binary_csv, index=False)
    multiclass_sweep_df.to_csv(multiclass_csv, index=False)

    plot_cost_accuracy_pareto(
        curves={
            "R2 TF-IDF binary (Train OOF)": binary_sweep_df,
            "R2 TF-IDF multiclass (Train OOF)": multiclass_sweep_df,
        },
        baselines=baselines,
        out_path=plot_png,
        title="R2 TF-IDF Binary vs Multiclass — Modeled Cost (USD, non-billed) — Train OOF (n=344)",
    )

    label_counts = {
        str(k): int(v) for k, v in frame["label"].value_counts().sort_index().items()
    }

    comparison = {
        "task_id": "ROUTER-02/R2-MULTICLASS-COMPARISON",
        "status": "TRAIN_ONLY_GROUP_OOF_DIAGNOSTIC",
        "diagnostic_only": True,
        "split": "train",
        "label_status_filter": "assigned",
        "scope_rows": int(len(frame)),
        "scope_groups": unique_groups,
        "source_counts": {k: int(v) for k, v in frame["source"].value_counts().sort_index().items()},
        "label_counts": label_counts,
        "n_splits": int(n_splits),
        "cross_split_groups_total": 0,
        "seed": int(seed),
        "c_value": float(c_value),
        "class_weight": class_weight,
        "reference_threshold": float(reference_threshold),
        "sweep_thresholds": list(SWEEP_THRESHOLDS),
        "cost_basis": "modeled_non_billed",
        "cost_note": (
            "All cost_usd_* figures are modeled non-billed estimates from labels.jsonl; "
            "actual billed API and local hardware costs are unknown."
        ),
        "multiclass_cumulative_monotonic_verified": monotonic_ok,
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
        },
        "baselines": baselines,
        "modes": {
            "binary": {
                "pareto_metrics": binary_pareto,
                "reference_policy": _policy_metrics(
                    frame,
                    _dispatch(binary_oof_scores, reference_threshold),
                    f"R2_tfidf_binary_group_oof_tau_{reference_threshold:g}",
                ),
                "per_tier_oof_metrics": _tier_oof_metrics(
                    frame, binary_oof_scores, reference_threshold
                ),
            },
            "multiclass": {
                "pareto_metrics": multiclass_pareto,
                "reference_policy": _policy_metrics(
                    frame,
                    _dispatch(multiclass_oof_scores, reference_threshold),
                    f"R2_tfidf_multiclass_group_oof_tau_{reference_threshold:g}",
                ),
                "per_tier_oof_metrics": _tier_oof_metrics(
                    frame, multiclass_oof_scores, reference_threshold
                ),
            },
        },
        "pareto_delta_multiclass_minus_binary": pareto_delta,
        "folds": fold_summaries,
        "heldout_metrics": None,
        "artifacts": {
            "binary_sweep_csv": {
                "path": _display_path(binary_csv),
                "sha256": _sha256(binary_csv),
            },
            "multiclass_sweep_csv": {
                "path": _display_path(multiclass_csv),
                "sha256": _sha256(multiclass_csv),
            },
            "cost_accuracy_plot_png": {
                "path": _display_path(plot_png),
                "sha256": _sha256(plot_png),
            },
        },
        "limitations": [
            "Train-only 5-fold GroupKFold OOF diagnostic on 344 assigned train rows; zero val/test leakage and no heldout generalization claim.",
            "All cost figures are modeled non-billed estimates from labels.jsonl; billed API/hardware costs are unknown.",
            "Severe class imbalance across canonical routing labels (especially labels 2 and 3) limits statistical power on this 344-row slice.",
        ],
    }

    comparison_json.write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return comparison


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels-jsonl", type=Path, default=DEFAULT_LABELS_JSONL)
    parser.add_argument("--dataset-jsonl", type=Path, default=DEFAULT_DATASET_JSONL)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--n-splits", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--c-value", type=float, default=1.0)
    parser.add_argument("--class-weight", choices=("none", "balanced"), default="none")
    parser.add_argument("--reference-threshold", type=float, default=0.5)
    args = parser.parse_args(argv)

    class_weight = None if args.class_weight == "none" else args.class_weight
    comparison = run_comparison(
        labels_jsonl=args.labels_jsonl,
        dataset_jsonl=args.dataset_jsonl,
        out_dir=args.out_dir,
        n_splits=args.n_splits,
        seed=args.seed,
        c_value=args.c_value,
        class_weight=class_weight,
        reference_threshold=args.reference_threshold,
    )
    print(json.dumps(comparison, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
