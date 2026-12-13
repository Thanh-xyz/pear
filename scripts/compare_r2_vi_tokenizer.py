"""Train-only 5-fold GroupKFold OOF benchmark: R2 TF-IDF raw vs pyvi Vietnamese word segmentation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from eval.plots import (
    compute_oracle_baseline,
    compute_pareto_metrics,
    plot_cost_accuracy_pareto,
)
from scripts.compare_r2_modes import (
    DEFAULT_DATASET_JSONL,
    SWEEP_THRESHOLDS,
    TARGET_COLUMNS,
    TIERS,
    _build_sweep_df,
    _dispatch,
    _display_path,
    _load_train_assigned,
    _policy_metrics,
    _sha256,
    _tier_oof_metrics,
)
from src.routers.base import validate_threshold
from src.routers.tfidf import TfidfRouter

DEFAULT_LABELS_JSONL = Path(
    "data/responses/resumable-labels-v1/snapshots/"
    "0d75f4a28a6d43c7a494b196435cf01f/labels.jsonl"
)
DEFAULT_OUT_DIR = Path("data/processed/audits/2026-12-12/r2-vi-tokenizer-train394")

CONFIGS: tuple[tuple[str, str, str | None], ...] = (
    ("R2_tfidf_binary_raw", "binary", None),
    ("R2_tfidf_binary_pyvi", "binary", "pyvi"),
    ("R2_tfidf_multiclass_raw", "multiclass", None),
    ("R2_tfidf_multiclass_pyvi", "multiclass", "pyvi"),
)


def _measure_single_question_latency_ms(
    router: TfidfRouter,
    questions: list[str],
    limit: int = 50,
) -> dict[str, Any]:
    sample = questions[: max(1, min(limit, len(questions)))]
    # Warm up once (important for lazy pyvi import & CRF model load)
    router.predict_proba([sample[0]])
    timings_ms = []
    for q in sample:
        t0 = perf_counter()
        router.predict_proba([q])
        timings_ms.append((perf_counter() - t0) * 1000.0)
    arr = np.asarray(timings_ms, dtype=float)
    return {
        "n_samples": int(len(arr)),
        "mean_ms": float(np.mean(arr)),
        "p50_ms": float(np.percentile(arr, 50)),
        "p95_ms": float(np.percentile(arr, 95)),
    }


def _delta(a: float | None, b: float | None) -> float | None:
    if a is None or b is None:
        return None
    return float(a - b)


def run_benchmark(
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

    frame, load_meta = _load_train_assigned(labels_jsonl, dataset_jsonl)
    groups = frame["group_id"].to_numpy()
    unique_groups = int(frame["group_id"].nunique())
    if unique_groups < n_splits:
        raise ValueError(
            f"Need at least {n_splits} unique groups for GroupKFold, found {unique_groups}"
        )

    splitter = GroupKFold(n_splits=n_splits)
    folds = list(splitter.split(frame, groups=groups))
    fold_summaries = []
    for fold_idx, (train_idx, val_idx) in enumerate(folds, start=1):
        train_groups = set(frame.iloc[train_idx]["group_id"])
        val_groups = set(frame.iloc[val_idx]["group_id"])
        if train_groups & val_groups:
            raise AssertionError(f"GroupKFold fold {fold_idx} leaked group_id across splits")
        fold_summaries.append(
            {
                "fold": fold_idx,
                "train_rows": int(len(train_idx)),
                "oof_rows": int(len(val_idx)),
                "train_groups": int(len(train_groups)),
                "oof_groups": int(len(val_groups)),
                "cross_split_groups": 0,
            }
        )

    baselines = {
        "B0_local": _policy_metrics(frame, np.full(len(frame), 0, dtype=int), "B0_local"),
        "B1_flash": _policy_metrics(frame, np.full(len(frame), 1, dtype=int), "B1_flash"),
        "B2_pro": _policy_metrics(frame, np.full(len(frame), 2, dtype=int), "B2_pro"),
        "Oracle": compute_oracle_baseline(frame),
    }

    fit_columns = ["question", *TARGET_COLUMNS]
    all_questions = frame["question"].tolist()
    results_by_name: dict[str, dict[str, Any]] = {}
    sweeps_by_name: dict[str, pd.DataFrame] = {}
    summary_rows: list[dict[str, Any]] = []

    for name, mode, word_tokenizer in CONFIGS:
        oof_scores = np.empty((len(frame), len(TIERS)), dtype=float)
        t_fit_start = perf_counter()
        for train_idx, val_idx in folds:
            train_df = frame.iloc[train_idx][fit_columns].reset_index(drop=True)
            val_questions = frame.iloc[val_idx]["question"].tolist()
            router = TfidfRouter(
                C=c_value,
                class_weight=class_weight,
                random_state=seed,
                mode=mode,
                word_tokenizer=word_tokenizer,
            ).fit(train_df)
            oof_scores[val_idx] = router.predict_proba(val_questions)
        oof_elapsed_s = perf_counter() - t_fit_start

        full_router = TfidfRouter(
            C=c_value,
            class_weight=class_weight,
            random_state=seed,
            mode=mode,
            word_tokenizer=word_tokenizer,
        ).fit(frame[fit_columns].reset_index(drop=True))
        word_vec = dict(full_router.vectorizer_.transformer_list)["word"]
        word_vocab_size = int(len(word_vec.vocabulary_))
        underscored_tokens = int(sum(1 for tok in word_vec.vocabulary_ if "_" in tok))
        latency_cpu = _measure_single_question_latency_ms(full_router, all_questions, limit=50)

        sweep_df = _build_sweep_df(frame, oof_scores, name)
        pareto = compute_pareto_metrics(sweep_df, baselines)
        ref_policy = _policy_metrics(
            frame,
            _dispatch(oof_scores, reference_threshold),
            f"{name}_group_oof_tau_{reference_threshold:g}",
        )
        per_tier = _tier_oof_metrics(frame, oof_scores, reference_threshold)
        tier_map = {item["tier"]: item for item in per_tier}

        sweeps_by_name[name] = sweep_df
        results_by_name[name] = {
            "mode": mode,
            "word_tokenizer": word_tokenizer,
            "oof_elapsed_s": round(oof_elapsed_s, 3),
            "word_vocab_size": word_vocab_size,
            "underscored_word_tokens": underscored_tokens,
            "latency_cpu_single_question": latency_cpu,
            "pareto_metrics": pareto,
            "reference_policy": ref_policy,
            "per_tier_oof_metrics": per_tier,
        }
        summary_rows.append(
            {
                "router": name,
                "mode": mode,
                "word_tokenizer": word_tokenizer or "none",
                "word_vocab_size": word_vocab_size,
                "underscored_word_tokens": underscored_tokens,
                "local_auc": tier_map["local"]["roc_auc"],
                "flash_auc": tier_map["flash"]["roc_auc"],
                "pro_auc": tier_map["pro"]["roc_auc"],
                "local_brier": tier_map["local"]["brier_score"],
                "acc_tau_0.5": ref_policy["accuracy"],
                "correct_tau_0.5": ref_policy["correct_count"],
                "cost_tau_0.5_usd": ref_policy["cost_total_usd"],
                "apgr": pareto.get("apgr"),
                "cpt_50": pareto.get("cpt_50"),
                "cpt_80": pareto.get("cpt_80"),
                "acc_at_30pct_b2_cost": pareto.get("acc_at_30pct_b2_cost"),
                "latency_p50_ms": latency_cpu["p50_ms"],
                "latency_p95_ms": latency_cpu["p95_ms"],
            }
        )

    resolved_out = out_dir.resolve()
    resolved_out.mkdir(parents=True, exist_ok=True)
    summary_csv = resolved_out / "summary_table.csv"
    plot_png = resolved_out / "cost_accuracy_vi_tokenizer.png"
    comparison_json = resolved_out / "comparison.json"

    pd.DataFrame(summary_rows).to_csv(summary_csv, index=False)
    plot_cost_accuracy_pareto(
        curves={
            "R2 binary (raw)": sweeps_by_name["R2_tfidf_binary_raw"],
            "R2 binary (pyvi)": sweeps_by_name["R2_tfidf_binary_pyvi"],
            "R2 multiclass (raw)": sweeps_by_name["R2_tfidf_multiclass_raw"],
            "R2 multiclass (pyvi)": sweeps_by_name["R2_tfidf_multiclass_pyvi"],
        },
        baselines=baselines,
        out_path=plot_png,
        title=f"R2 TF-IDF Raw vs Pyvi Word Segmentation — Train OOF (n={len(frame)}, modeled USD)",
    )

    deltas = {
        "binary_pyvi_minus_raw": {
            metric: _delta(
                results_by_name["R2_tfidf_binary_pyvi"]["pareto_metrics"].get(metric),
                results_by_name["R2_tfidf_binary_raw"]["pareto_metrics"].get(metric),
            )
            for metric in ("apgr", "cpt_50", "cpt_80", "acc_at_30pct_b2_cost")
        },
        "multiclass_pyvi_minus_raw": {
            metric: _delta(
                results_by_name["R2_tfidf_multiclass_pyvi"]["pareto_metrics"].get(metric),
                results_by_name["R2_tfidf_multiclass_raw"]["pareto_metrics"].get(metric),
            )
            for metric in ("apgr", "cpt_50", "cpt_80", "acc_at_30pct_b2_cost")
        },
    }

    report = {
        "task_id": "ROUTER-02/R2-VI-TOKENIZER-EXPERIMENT",
        "status": "TRAIN_ONLY_GROUP_OOF_DIAGNOSTIC",
        "diagnostic_only": True,
        "split": "train",
        "scope_rows": int(len(frame)),
        "scope_groups": unique_groups,
        "source_counts": {k: int(v) for k, v in frame["source"].value_counts().sort_index().items()},
        "label_counts": {str(k): int(v) for k, v in frame["label"].value_counts().sort_index().items()},
        "n_splits": int(n_splits),
        "cross_split_groups_total": 0,
        "seed": int(seed),
        "c_value": float(c_value),
        "class_weight": class_weight,
        "reference_threshold": float(reference_threshold),
        "sweep_thresholds": list(SWEEP_THRESHOLDS),
        "cost_basis": "modeled_non_billed",
        "inputs": {
            "labels_jsonl": {"path": _display_path(labels_jsonl), "sha256": _sha256(labels_jsonl)},
            "dataset_jsonl": {"path": _display_path(dataset_jsonl), "sha256": _sha256(dataset_jsonl)},
            **load_meta,
        },
        "baselines": baselines,
        "routers": results_by_name,
        "deltas": deltas,
        "folds": fold_summaries,
        "heldout_metrics": None,
        "artifacts": {
            "summary_table_csv": {"path": _display_path(summary_csv), "sha256": _sha256(summary_csv)},
            "cost_accuracy_plot_png": {"path": _display_path(plot_png), "sha256": _sha256(plot_png)},
        },
        "limitations": [
            f"Train-only 5-fold GroupKFold OOF diagnostic on {len(frame)} assigned train rows; 0 val/test rows.",
            "All cost figures are modeled non-billed estimates from labels.jsonl; billed API/hardware costs are unknown.",
            "Only pyvi was evaluated in this Python 3.14 environment; underthesea was not installed.",
        ],
    }

    comparison_json.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return report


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
    report = run_benchmark(
        labels_jsonl=args.labels_jsonl,
        dataset_jsonl=args.dataset_jsonl,
        out_dir=args.out_dir,
        n_splits=args.n_splits,
        seed=args.seed,
        c_value=args.c_value,
        class_weight=class_weight,
        reference_threshold=args.reference_threshold,
    )
    print(json.dumps(
        {
            "scope_rows": report["scope_rows"],
            "scope_groups": report["scope_groups"],
            "deltas": report["deltas"],
            "artifacts": report["artifacts"],
        },
        ensure_ascii=False,
        indent=2,
        allow_nan=False,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
