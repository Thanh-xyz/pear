"""Train-only 5-fold GroupKFold diagnostic audit for R2 TfidfRouter."""
from __future__ import annotations

import argparse
from hashlib import sha256
import inspect
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from src.routers.base import validate_threshold
from src.routers.tfidf import TfidfRouter
from src.routers.tree import DecisionTreeRouter

TIERS = ("local", "flash", "pro")
TARGET_COLUMNS = tuple(f"correct_{tier}" for tier in TIERS)
COST_COLUMNS = tuple(f"cost_usd_{tier}" for tier in TIERS)
DEFAULT_LABELS_JSONL = Path(
    "data/responses/resumable-labels-v1/snapshots/"
    "be6cecaa17f440ca862282d0bcea1e0d/labels.jsonl"
)
DEFAULT_DATASET_JSONL = Path(
    "data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl"
)
DEFAULT_SWEEP_THRESHOLDS = tuple(round(0.05 * i, 2) for i in range(1, 20))


def _sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(resolved)


def _coerce_binary(value, column: str, row_id: str) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value in (0, 1):
        return bool(int(value))
    raise ValueError(f"Non-binary value in {column} for id={row_id}: {value!r}")


def _coerce_cost(value) -> float:
    if value is None:
        return float("nan")
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return float("nan")
    return numeric if np.isfinite(numeric) else float("nan")


def _load_train_assigned(labels_path: Path, dataset_path: Path) -> tuple[pd.DataFrame, dict]:
    if not labels_path.is_file():
        raise FileNotFoundError(f"Labels JSONL not found: {labels_path}")
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Dataset JSONL not found: {dataset_path}")

    assigned_rows = {}
    total_label_rows = 0
    skipped_non_train = 0
    skipped_unassigned_train = 0
    dataset_versions = set()
    dataset_sha256s = set()

    with labels_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            total_label_rows += 1
            split = record.get("split")
            status = record.get("label_status")
            if split != "train":
                skipped_non_train += 1
                continue
            if status != "assigned":
                skipped_unassigned_train += 1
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
        raise ValueError("No assigned train rows found in labels JSONL")

    questions_by_id = {}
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

        row = {
            "id": row_id,
            "source": str(label_rec["source"]),
            "split": "train",
            "group_id": str(label_rec["group_id"]),
            "label_status": str(label_rec["label_status"]),
            "question_content_sha256": str(label_rec["question_content_sha256"]),
            "question": question,
        }
        for tier in TIERS:
            row[f"correct_{tier}"] = _coerce_binary(
                label_rec.get(f"correct_{tier}"), f"correct_{tier}", row_id
            )
            row[f"cost_usd_{tier}"] = _coerce_cost(label_rec.get(f"cost_usd_{tier}"))
        joined.append(row)

    frame = pd.DataFrame(joined)
    if not frame["split"].eq("train").all():
        raise ValueError("Train-only enforcement failed")
    if not frame["label_status"].eq("assigned").all():
        raise ValueError("Assigned-only enforcement failed")

    meta = {
        "total_label_rows_scanned": total_label_rows,
        "skipped_non_train_rows": skipped_non_train,
        "skipped_unassigned_train_rows": skipped_unassigned_train,
        "val_rows_loaded": 0,
        "test_rows_loaded": 0,
        "dataset_versions": sorted(dataset_versions),
        "dataset_sha256_in_labels": sorted(dataset_sha256s),
    }
    return frame, meta


def _build_tfidf_router(c_value: float, seed: int) -> TfidfRouter:
    signature = inspect.signature(TfidfRouter.__init__)
    params = signature.parameters
    kwargs = {}
    if "C" in params:
        kwargs["C"] = float(c_value)
    elif "c" in params:
        kwargs["c"] = float(c_value)
    elif "c_value" in params:
        kwargs["c_value"] = float(c_value)
    if "random_state" in params:
        kwargs["random_state"] = int(seed)
    elif "seed" in params:
        kwargs["seed"] = int(seed)
    if "class_weight" in params:
        kwargs["class_weight"] = None
    return TfidfRouter(**kwargs)


def _dispatch(scores: np.ndarray, threshold: float) -> np.ndarray:
    scores = np.asarray(scores, dtype=float)
    selected = []
    for row in scores:
        eligible = np.flatnonzero(row >= threshold)
        selected.append(int(eligible[0]) if len(eligible) else 2)
    return np.asarray(selected, dtype=int)


def _policy_metrics(frame: pd.DataFrame, selected: np.ndarray, policy: str) -> dict:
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


def _tier_oof_metrics(frame: pd.DataFrame, oof_scores: np.ndarray, threshold: float) -> list[dict]:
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
                "true_positive": int((y_pred & y_true).sum()),
                "true_negative": int((~y_pred & ~y_true).sum()),
                "false_positive": int((y_pred & ~y_true).sum()),
                "false_negative": int((~y_pred & y_true).sum()),
                "accuracy": float((y_pred == y_true).mean()),
                "brier_score": float(np.mean((y_score - y_true.astype(float)) ** 2)),
                "score_mean": float(np.mean(y_score)),
                "roc_auc": roc_auc,
            }
        )
    return results


def _measure_routing_overhead(
    router: TfidfRouter, questions: list[str], threshold: float
) -> tuple[np.ndarray, dict]:
    timings_ms = np.empty(len(questions), dtype=float)
    for idx, question in enumerate(questions):
        started = perf_counter()
        _dispatch(router.predict_proba([question]), threshold)
        timings_ms[idx] = (perf_counter() - started) * 1000.0
    summary = {
        "n_measured": int(len(timings_ms)),
        "mean_ms": float(np.mean(timings_ms)),
        "p50_ms": float(np.percentile(timings_ms, 50)),
        "p95_ms": float(np.percentile(timings_ms, 95)),
        "mean_s": float(np.mean(timings_ms) / 1000.0),
        "p50_s": float(np.percentile(timings_ms, 50) / 1000.0),
        "p95_s": float(np.percentile(timings_ms, 95) / 1000.0),
    }
    return timings_ms, summary


def run_audit(
    labels_jsonl: Path,
    dataset_jsonl: Path,
    out_dir: Path,
    n_splits: int = 5,
    seed: int = 42,
    c_value: float = 1.0,
    threshold: float = 0.5,
) -> dict:
    threshold = validate_threshold(threshold)
    if n_splits < 2:
        raise ValueError("n_splits must be at least 2")
    if c_value <= 0 or not np.isfinite(c_value):
        raise ValueError("c_value must be a finite positive float")

    resolved_out = out_dir.resolve()
    if resolved_out.exists() and any(resolved_out.iterdir()):
        raise ValueError(f"Refusing to overwrite non-empty output directory: {resolved_out}")

    frame, load_meta = _load_train_assigned(labels_jsonl, dataset_jsonl)
    groups = frame["group_id"].to_numpy()
    unique_groups = int(frame["group_id"].nunique())
    if unique_groups < n_splits:
        raise ValueError(
            f"Need at least {n_splits} unique groups for GroupKFold, found {unique_groups}"
        )

    splitter = GroupKFold(n_splits=n_splits)
    r2_oof_scores = np.empty((len(frame), len(TIERS)), dtype=float)
    r1_oof_scores = np.empty((len(frame), len(TIERS)), dtype=float)
    fold_ids = np.empty(len(frame), dtype=int)
    fold_summaries = []

    fit_columns = ["question", *TARGET_COLUMNS]
    for fold, (train_idx, val_idx) in enumerate(splitter.split(frame, groups=groups), start=1):
        train_groups = set(frame.iloc[train_idx]["group_id"])
        val_groups = set(frame.iloc[val_idx]["group_id"])
        overlap = train_groups & val_groups
        if overlap:
            raise AssertionError(
                f"GroupKFold fold {fold} crossed {len(overlap)} group_id(s)"
            )

        train_df = frame.iloc[train_idx][fit_columns].reset_index(drop=True)
        val_questions = frame.iloc[val_idx]["question"].tolist()

        r2_router = _build_tfidf_router(c_value=c_value, seed=seed).fit(train_df)
        r2_oof_scores[val_idx] = r2_router.predict_proba(val_questions)

        r1_router = DecisionTreeRouter(max_depth=4, random_state=seed).fit(train_df)
        r1_oof_scores[val_idx] = r1_router.predict_proba(val_questions)

        fold_ids[val_idx] = fold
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

    r2_selected = _dispatch(r2_oof_scores, threshold)
    r1_selected = _dispatch(r1_oof_scores, threshold)

    full_r2_router = _build_tfidf_router(c_value=c_value, seed=seed).fit(
        frame[fit_columns].reset_index(drop=True)
    )
    overhead_ms, overhead_summary = _measure_routing_overhead(
        full_r2_router, frame["question"].tolist(), threshold
    )

    policy_comparison = [
        _policy_metrics(frame, np.full(len(frame), 0, dtype=int), "B0_local"),
        _policy_metrics(frame, np.full(len(frame), 1, dtype=int), "B1_flash"),
        _policy_metrics(frame, np.full(len(frame), 2, dtype=int), "B2_pro"),
        _policy_metrics(frame, r1_selected, f"R1_tree_group_oof_tau_{threshold:g}"),
        _policy_metrics(frame, r2_selected, f"R2_tfidf_group_oof_tau_{threshold:g}"),
    ]

    sweep_grid = sorted({*DEFAULT_SWEEP_THRESHOLDS, round(float(threshold), 6)})
    sweep_rows = []
    for tau in sweep_grid:
        sel = _dispatch(r2_oof_scores, tau)
        row = _policy_metrics(frame, sel, f"R2_tfidf_group_oof_tau_{tau:g}")
        row["threshold"] = float(tau)
        row["diagnostic_only"] = True
        sweep_rows.append(row)
    sweep_df = pd.DataFrame(sweep_rows)[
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

    oof_df = pd.DataFrame(
        {
            "id": frame["id"],
            "source": frame["source"],
            "split": frame["split"],
            "group_id": frame["group_id"],
            "fold": fold_ids,
            "question_content_sha256": frame["question_content_sha256"],
            "p_local": r2_oof_scores[:, 0],
            "p_flash": r2_oof_scores[:, 1],
            "p_pro": r2_oof_scores[:, 2],
            "selected_tier_r2": [TIERS[idx] for idx in r2_selected],
            "correct_local": frame["correct_local"].astype(bool),
            "correct_flash": frame["correct_flash"].astype(bool),
            "correct_pro": frame["correct_pro"].astype(bool),
            "correct_r2": [
                bool(frame.iloc[i][f"correct_{TIERS[t]}"]) for i, t in enumerate(r2_selected)
            ],
            "modeled_cost_usd_r2": [
                float(frame.iloc[i][f"cost_usd_{TIERS[t]}"]) for i, t in enumerate(r2_selected)
            ],
            "selected_tier_r1_tree": [TIERS[idx] for idx in r1_selected],
            "correct_r1_tree": [
                bool(frame.iloc[i][f"correct_{TIERS[t]}"]) for i, t in enumerate(r1_selected)
            ],
            "modeled_cost_usd_r1_tree": [
                float(frame.iloc[i][f"cost_usd_{TIERS[t]}"]) for i, t in enumerate(r1_selected)
            ],
            "router_overhead_ms": overhead_ms,
        }
    )

    audit = {
        "task_id": "ROUTER-02/R2-TFIDF-DEVELOPMENT",
        "status": "TRAIN_ONLY_GROUP_OOF_DIAGNOSTIC",
        "split": "train",
        "label_status_filter": "assigned",
        "scope_rows": int(len(frame)),
        "scope_groups": unique_groups,
        "source_counts": {k: int(v) for k, v in frame["source"].value_counts().sort_index().items()},
        "n_splits": int(n_splits),
        "cross_split_groups_total": 0,
        "seed": int(seed),
        "c_value": float(c_value),
        "class_weight": None,
        "threshold": float(threshold),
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
        "r2_per_tier_oof_metrics": _tier_oof_metrics(frame, r2_oof_scores, threshold),
        "r1_tree_per_tier_oof_metrics": _tier_oof_metrics(frame, r1_oof_scores, threshold),
        "policy_comparison": policy_comparison,
        "routing_overhead_latency": overhead_summary,
        "folds": fold_summaries,
        "threshold_sweep_diagnostic_only": True,
        "heldout_metrics": None,
        "calibrated_correctness_probabilities": False,
        "cost_note": (
            "All cost_usd_* figures are modeled non-billed estimates from labels.jsonl; "
            "actual billed API and local hardware costs are unknown."
        ),
        "limitations": [
            "Train-only diagnostic audit on assigned train snapshot; no val/test or generalization claim.",
            "Threshold sweep is computed on train OOF for diagnostic visibility only; no heldout tuning.",
            "Per-tier LogisticRegression scores are uncalibrated and not normalized across tiers.",
            "Severe class imbalance on flash and pro tiers limits statistical power of per-tier ROC-AUC.",
        ],
    }

    resolved_out.mkdir(parents=True, exist_ok=True)
    (resolved_out / "audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    oof_df.to_csv(resolved_out / "oof_predictions.csv", index=False)
    sweep_df.to_csv(resolved_out / "threshold_sweep.csv", index=False)
    return audit


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels-jsonl", type=Path, default=DEFAULT_LABELS_JSONL)
    parser.add_argument("--dataset-jsonl", type=Path, default=DEFAULT_DATASET_JSONL)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--n-splits", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--c-value", type=float, default=1.0)
    parser.add_argument("--threshold", type=float, default=0.5)
    args = parser.parse_args(argv)

    audit = run_audit(
        labels_jsonl=args.labels_jsonl,
        dataset_jsonl=args.dataset_jsonl,
        out_dir=args.out_dir,
        n_splits=args.n_splits,
        seed=args.seed,
        c_value=args.c_value,
        threshold=args.threshold,
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
