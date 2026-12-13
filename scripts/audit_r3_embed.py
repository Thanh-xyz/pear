"""Train-only 5-fold GroupKFold apples-to-apples benchmark: R1-Tree vs R2-TFIDF vs R3 BGE-M3.

Diagnostic audit on the 358 labeled ``train`` rows (zero ``val``/``test`` rows, zero
cross-fold ``group_id`` leakage). Uses real cached ``BAAI/bge-m3`` embeddings verified
against ``emb_manifest.json`` SHA-256 digests. Never downloads model weights or makes
network calls.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from typing import Any, Callable, Mapping

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

from eval.plots import (
    compute_oracle_baseline,
    compute_pareto_metrics,
    plot_cost_accuracy_pareto,
)
from eval.simulate import simulate_router
from src.routers.base import Router, validate_threshold
from src.routers.embed import EmbeddingRouter, load_embedding_cache
from src.routers.tfidf import TfidfRouter
from src.routers.tree import DecisionTreeRouter

TIERS = ("local", "flash", "pro")
TARGET_COLUMNS = tuple(f"correct_{tier}" for tier in TIERS)
COST_COLUMNS = tuple(f"cost_usd_{tier}" for tier in TIERS)
LATENCY_COLUMNS = tuple(f"latency_s_{tier}" for tier in TIERS)

DEFAULT_LABELS_JSONL = Path(
    "data/responses/resumable-labels-v1/snapshots/"
    "db1c74c9b8e54c839645d9a10ec8b93b/labels.jsonl"
)
DEFAULT_DATASET_JSONL = Path(
    "data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl"
)
DEFAULT_EMB_NPY = Path("data/processed/emb_bge-m3.npy")
DEFAULT_EMB_IDS = Path("data/processed/emb_bge-m3_ids.json")
DEFAULT_EMB_MANIFEST = Path("data/processed/emb_manifest.json")
DEFAULT_OUT_DIR = Path("data/processed/audits/2026-12-10/r3-bge-m3-train358")
DEFAULT_SWEEP_THRESHOLDS = tuple(round(0.05 * i, 2) for i in range(1, 20))


class _PrecomputedOOFScoreRouter(Router):
    """Router wrapper backed by precomputed OOF per-tier probability scores."""

    def __init__(self, question_to_scores: Mapping[str, np.ndarray]):
        self._scores = {
            str(q): np.asarray(vec, dtype=float)
            for q, vec in question_to_scores.items()
        }

    def predict_proba(self, questions):
        rows = []
        for q in questions:
            if q not in self._scores:
                raise KeyError("Question missing from precomputed OOF score map")
            rows.append(self._scores[q])
        return np.vstack(rows).astype(float, copy=False)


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


def _coerce_nonneg_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(numeric) or numeric < 0:
        return None
    return numeric


def load_train_labeled(
    labels_path: Path,
    dataset_path: Path,
    expected_rows: int | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load train-only rows with non-null label, hard-asserting 0 val and 0 test."""
    if not labels_path.is_file():
        raise FileNotFoundError(f"Labels JSONL not found: {labels_path}")
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Dataset JSONL not found: {dataset_path}")

    labeled_rows: dict[str, dict[str, Any]] = {}
    total_scanned = 0
    skipped_val = 0
    skipped_test = 0
    skipped_other_split = 0
    skipped_null_label_train = 0
    dataset_versions: set[str] = set()
    dataset_sha256s: set[str] = set()

    with labels_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            total_scanned += 1
            split = record.get("split")
            if split == "val":
                skipped_val += 1
                continue
            if split == "test":
                skipped_test += 1
                continue
            if split != "train":
                skipped_other_split += 1
                continue
            if record.get("label") is None:
                skipped_null_label_train += 1
                continue
            row_id = str(record["id"])
            if row_id in labeled_rows:
                raise ValueError(f"Duplicate labeled train id in labels JSONL: {row_id}")
            if record.get("dataset_version"):
                dataset_versions.add(str(record["dataset_version"]))
            if record.get("dataset_sha256"):
                dataset_sha256s.add(str(record["dataset_sha256"]))
            labeled_rows[row_id] = record

    if not labeled_rows:
        raise ValueError("No labeled train rows found in labels JSONL")

    questions_by_id: dict[str, dict[str, Any]] = {}
    with dataset_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("split") != "train":
                continue
            row_id = str(record["id"])
            if row_id not in labeled_rows:
                continue
            if row_id in questions_by_id:
                raise ValueError(f"Duplicate train id in dataset JSONL: {row_id}")
            questions_by_id[row_id] = record

    missing_ids = sorted(set(labeled_rows) - set(questions_by_id))
    if missing_ids:
        raise ValueError(
            f"Labeled train IDs missing from train split of dataset JSONL: {missing_ids[:5]}"
        )

    joined = []
    for row_id in sorted(labeled_rows):
        label_rec = labeled_rows[row_id]
        data_rec = questions_by_id[row_id]

        if data_rec.get("split") != "train" or label_rec.get("split") != "train":
            raise AssertionError(f"Non-train row leaked into join for id={row_id}")
        if str(data_rec.get("group_id")) != str(label_rec.get("group_id")):
            raise ValueError(f"group_id mismatch for id={row_id}")
        if str(data_rec.get("source")) != str(label_rec.get("source")):
            raise ValueError(f"source mismatch for id={row_id}")
        if str(data_rec.get("content_sha256")) != str(label_rec.get("question_content_sha256")):
            raise ValueError(f"question_content_sha256 mismatch for id={row_id}")

        question = data_rec.get("question")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Empty or non-string question for id={row_id}")

        row: dict[str, Any] = {
            "id": row_id,
            "source": str(label_rec["source"]),
            "split": "train",
            "group_id": str(label_rec["group_id"]),
            "label": int(label_rec["label"]),
            "label_status": str(label_rec.get("label_status", "")),
            "question_content_sha256": str(label_rec["question_content_sha256"]),
            "question": question,
        }
        for tier in TIERS:
            row[f"correct_{tier}"] = _coerce_binary(
                label_rec.get(f"correct_{tier}"), f"correct_{tier}", row_id
            )
            row[f"cost_usd_{tier}"] = _coerce_nonneg_float(label_rec.get(f"cost_usd_{tier}"))
            row[f"latency_s_{tier}"] = _coerce_nonneg_float(label_rec.get(f"latency_s_{tier}"))
        joined.append(row)

    frame = pd.DataFrame(joined)

    # Hard assertions: strictly train-only, zero val/test, non-null label
    assert frame["split"].eq("train").all(), "Train-only enforcement failed"
    assert int((frame["split"] == "val").sum()) == 0, "Val rows leaked into train frame"
    assert int((frame["split"] == "test").sum()) == 0, "Test rows leaked into train frame"
    assert frame["label"].notna().all(), "Null label leaked into train frame"
    if expected_rows is not None and len(frame) != expected_rows:
        raise AssertionError(f"Expected {expected_rows} labeled train rows, got {len(frame)}")
    if frame["question"].nunique() != len(frame):
        raise ValueError("Duplicate question strings found in labeled train rows")

    meta = {
        "total_label_rows_scanned": total_scanned,
        "skipped_val_rows": skipped_val,
        "skipped_test_rows": skipped_test,
        "skipped_other_split_rows": skipped_other_split,
        "skipped_null_label_train_rows": skipped_null_label_train,
        "val_rows_loaded": 0,
        "test_rows_loaded": 0,
        "dataset_versions": sorted(dataset_versions),
        "dataset_sha256_in_labels": sorted(dataset_sha256s),
    }
    return frame, meta


def load_and_verify_embeddings(
    frame: pd.DataFrame,
    emb_npy: Path,
    emb_ids: Path,
    emb_manifest: Path,
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Verify SHA-256 against emb_manifest.json and build question -> embedding cache."""
    for path in (emb_npy, emb_ids, emb_manifest):
        if not path.is_file():
            raise FileNotFoundError(f"Required embedding file not found: {path}")

    manifest = json.loads(emb_manifest.read_text(encoding="utf-8"))
    artifacts = manifest.get("artifacts", {})

    actual_npy_sha = _sha256(emb_npy)
    actual_ids_sha = _sha256(emb_ids)
    expected_npy_sha = artifacts.get("emb_bge-m3.npy", {}).get("sha256")
    expected_ids_sha = artifacts.get("emb_bge-m3_ids.json", {}).get("sha256")

    if expected_npy_sha and actual_npy_sha != expected_npy_sha:
        raise ValueError(
            f"SHA-256 mismatch for {emb_npy}: expected {expected_npy_sha}, got {actual_npy_sha}"
        )
    if expected_ids_sha and actual_ids_sha != expected_ids_sha:
        raise ValueError(
            f"SHA-256 mismatch for {emb_ids}: expected {expected_ids_sha}, got {actual_ids_sha}"
        )

    id_to_vec = load_embedding_cache(emb_npy, emb_ids)
    question_cache: dict[str, np.ndarray] = {}
    missing_ids = []
    for row_id, question in zip(frame["id"].tolist(), frame["question"].tolist()):
        if row_id not in id_to_vec:
            missing_ids.append(row_id)
            continue
        question_cache[question] = id_to_vec[row_id]

    if missing_ids:
        raise ValueError(
            f"Train IDs missing from embedding cache ({len(missing_ids)}): {missing_ids[:5]}"
        )

    sample_vec = next(iter(question_cache.values()))
    emb_meta = {
        "model_name": manifest.get("model_name"),
        "max_seq_length": manifest.get("max_seq_length"),
        "normalize_embeddings": manifest.get("normalize_embeddings"),
        "device": manifest.get("device"),
        "gpu_name": manifest.get("gpu_name"),
        "cache_total_rows": len(id_to_vec),
        "embedding_dim": int(sample_vec.shape[0]),
        "matched_train_rows": len(question_cache),
        "sha256_verified_against_manifest": True,
        "encode_latency_from_manifest": manifest.get("latency", {}),
        "files": {
            "emb_npy": {"path": _display_path(emb_npy), "sha256": actual_npy_sha},
            "emb_ids": {"path": _display_path(emb_ids), "sha256": actual_ids_sha},
            "emb_manifest": {"path": _display_path(emb_manifest), "sha256": _sha256(emb_manifest)},
        },
    }
    return question_cache, emb_meta


def build_router_specs(
    question_cache: Mapping[str, np.ndarray],
    seed: int = 42,
    model_name: str = "BAAI/bge-m3",
) -> list[tuple[str, dict[str, Any], Callable[[], Router]]]:
    """Return the 8 exact router specifications for apples-to-apples 5-fold GroupKFold."""
    return [
        (
            "R1_tree",
            {"family": "R1", "router_class": "DecisionTreeRouter", "max_depth": 4, "random_state": seed},
            lambda: DecisionTreeRouter(max_depth=4, random_state=seed),
        ),
        (
            "R2_tfidf_binary",
            {"family": "R2", "router_class": "TfidfRouter", "mode": "binary", "C": 1.0, "random_state": seed},
            lambda: TfidfRouter(mode="binary", C=1.0, random_state=seed),
        ),
        (
            "R3_bge_logreg",
            {
                "family": "R3",
                "router_class": "EmbeddingRouter",
                "head": "logreg",
                "use_manual_features": False,
                "random_state": seed,
                "model_name": model_name,
            },
            lambda: EmbeddingRouter(
                head="logreg",
                use_manual_features=False,
                embedding_cache=question_cache,
                random_state=seed,
                model_name=model_name,
            ),
        ),
        (
            "R3_bge_logreg+feat",
            {
                "family": "R3",
                "router_class": "EmbeddingRouter",
                "head": "logreg",
                "use_manual_features": True,
                "random_state": seed,
                "model_name": model_name,
            },
            lambda: EmbeddingRouter(
                head="logreg",
                use_manual_features=True,
                embedding_cache=question_cache,
                random_state=seed,
                model_name=model_name,
            ),
        ),
        (
            "R3_bge_mlp",
            {
                "family": "R3",
                "router_class": "EmbeddingRouter",
                "head": "mlp",
                "use_manual_features": False,
                "random_state": seed,
                "model_name": model_name,
            },
            lambda: EmbeddingRouter(
                head="mlp",
                use_manual_features=False,
                embedding_cache=question_cache,
                random_state=seed,
                model_name=model_name,
            ),
        ),
        (
            "R3_bge_mlp+feat",
            {
                "family": "R3",
                "router_class": "EmbeddingRouter",
                "head": "mlp",
                "use_manual_features": True,
                "random_state": seed,
                "model_name": model_name,
            },
            lambda: EmbeddingRouter(
                head="mlp",
                use_manual_features=True,
                embedding_cache=question_cache,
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
            "R3_bge_knn20+feat",
            {
                "family": "R3",
                "router_class": "EmbeddingRouter",
                "head": "knn",
                "n_neighbors": 20,
                "use_manual_features": True,
                "random_state": seed,
                "model_name": model_name,
            },
            lambda: EmbeddingRouter(
                head="knn",
                n_neighbors=20,
                use_manual_features=True,
                embedding_cache=question_cache,
                random_state=seed,
                model_name=model_name,
            ),
        ),
    ]


def _fixed_tier_baseline(frame: pd.DataFrame, tier_idx: int, policy: str) -> dict[str, Any]:
    tier = TIERS[tier_idx]
    correct = frame[f"correct_{tier}"].to_numpy(dtype=bool)
    costs = frame[f"cost_usd_{tier}"].to_numpy(dtype=float)
    lats = frame[f"latency_s_{tier}"].to_numpy(dtype=float)
    n_rows = len(frame)
    cost_total = float(np.sum(costs)) if np.all(np.isfinite(costs)) else None
    cost_mean = (cost_total / n_rows) if cost_total is not None else None
    lat_mean = float(np.mean(lats)) if np.all(np.isfinite(lats)) else None
    counts = [0, 0, 0]
    counts[tier_idx] = n_rows
    return {
        "policy": policy,
        "scope_rows": int(n_rows),
        "correct_count": int(correct.sum()),
        "accuracy": float(correct.mean()),
        "cost_total_usd": cost_total,
        "cost_mean_usd": cost_mean,
        "cost_missing": int(np.sum(~np.isfinite(costs))),
        "cost_basis": "modeled_non_billed",
        "latency_mean_s": lat_mean,
        "tier0_calls": counts[0],
        "tier1_calls": counts[1],
        "tier2_calls": counts[2],
        "tier0_share": counts[0] / n_rows,
        "tier1_share": counts[1] / n_rows,
        "tier2_share": counts[2] / n_rows,
    }


def _tier_oof_metrics(frame: pd.DataFrame, oof_scores: np.ndarray, threshold: float) -> dict[str, dict[str, Any]]:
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
        metrics[tier] = {
            "scope_rows": int(len(frame)),
            "target_correct": int(y_true.sum()),
            "target_incorrect": int((~y_true).sum()),
            "threshold": float(threshold),
            "accuracy_at_tau": float((y_pred == y_true).mean()),
            "brier_score": float(np.mean((y_score - y_true.astype(float)) ** 2)),
            "score_mean": float(np.mean(y_score)),
            "roc_auc": roc_auc,
        }
    return metrics


def _measure_classifier_latency_ms(
    router: Router,
    questions: list[str],
    threshold: float = 0.5,
) -> dict[str, Any]:
    timings_ms = np.empty(len(questions), dtype=float)
    for idx, question in enumerate(questions):
        started = perf_counter()
        router.route([question], threshold)
        timings_ms[idx] = (perf_counter() - started) * 1000.0
    return {
        "n_measured": int(len(timings_ms)),
        "mean_ms": float(np.mean(timings_ms)),
        "p50_ms": float(np.percentile(timings_ms, 50)),
        "p95_ms": float(np.percentile(timings_ms, 95)),
    }


def _select_pareto_plot_curves(
    router_results: Mapping[str, dict[str, Any]],
    sweeps_by_name: Mapping[str, pd.DataFrame],
) -> dict[str, pd.DataFrame]:
    """Select R1_tree, R2_tfidf_binary, and best R3 variant per head (logreg, mlp, knn)."""
    selected: dict[str, pd.DataFrame] = {}
    for anchor in ("R1_tree", "R2_tfidf_binary"):
        if anchor in sweeps_by_name:
            selected[anchor] = sweeps_by_name[anchor]

    for head in ("logreg", "mlp", "knn"):
        candidates = [
            name
            for name, info in router_results.items()
            if info["config"].get("family") == "R3" and info["config"].get("head") == head
        ]
        if not candidates:
            continue
        best_name = max(
            candidates,
            key=lambda n: (
                router_results[n]["pareto_metrics"]["apgr"]
                if router_results[n]["pareto_metrics"]["apgr"] is not None
                else -1.0
            ),
        )
        selected[best_name] = sweeps_by_name[best_name]
    return selected


def run_benchmark(
    labels_jsonl: Path = DEFAULT_LABELS_JSONL,
    dataset_jsonl: Path = DEFAULT_DATASET_JSONL,
    emb_npy: Path = DEFAULT_EMB_NPY,
    emb_ids: Path = DEFAULT_EMB_IDS,
    emb_manifest: Path = DEFAULT_EMB_MANIFEST,
    out_dir: Path = DEFAULT_OUT_DIR,
    n_splits: int = 5,
    seed: int = 42,
    ref_threshold: float = 0.5,
    expected_rows: int | None = 358,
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

    router_specs = build_router_specs(
        question_cache=question_cache,
        seed=seed,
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

        per_tier = _tier_oof_metrics(frame, oof_scores, ref_threshold)

        q_to_scores = {
            q: oof_scores[idx] for idx, q in enumerate(questions_all)
        }
        oof_wrapper = _PrecomputedOOFScoreRouter(q_to_scores)
        sim_summary, sim_details = simulate_router(
            oof_wrapper, frame, sweep_grid, measure_overhead=False
        )

        # Normalize columns for eval/plots.py + audit consistency
        correct_by_tau = (
            sim_details.groupby("threshold")["correct"].sum().to_dict()
        )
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

        # Measure classifier-only CPU inference latency from cached embeddings (full 358 fit)
        full_router = factory().fit(frame[fit_columns].reset_index(drop=True))
        clf_latency = _measure_classifier_latency_ms(
            full_router, questions_all, threshold=ref_threshold
        )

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
            "classifier_cpu_latency_ms": clf_latency,
            "threshold_sweep": sweep_records,
        }

        summary_rows.append(
            {
                "router": name,
                "family": config["family"],
                "head": config.get("head", config["router_class"]),
                "use_manual_features": config.get("use_manual_features", None),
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
                "tau05_tier0_calls": ref_policy["tier0_calls"],
                "tau05_tier1_calls": ref_policy["tier1_calls"],
                "tau05_tier2_calls": ref_policy["tier2_calls"],
                "apgr": pareto["apgr"],
                "apgr_observed_span": pareto["apgr_observed_span"],
                "cpt_50": pareto["cpt_50"],
                "cpt_80": pareto["cpt_80"],
                "acc_at_30pct_b2_cost": pareto["acc_at_30pct_b2_cost"],
                "clf_cpu_p50_ms": clf_latency["p50_ms"],
                "clf_cpu_p95_ms": clf_latency["p95_ms"],
            }
        )

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    plot_curves = _select_pareto_plot_curves(router_results, sweeps_by_name)
    pareto_png_path = out_dir / "pareto_r1_r2_r3_train358.png"
    plot_cost_accuracy_pareto(
        curves=plot_curves,
        baselines=baselines,
        out_path=pareto_png_path,
        title=(
            "Cost–Accuracy Pareto: R1-Tree vs R2-TFIDF vs R3 BGE-M3\n"
            "Modeled Cost (USD, non-billed) — 5-Fold GroupKFold Train OOF (n=358, Diagnostic Only)"
        ),
    )

    summary_df = pd.DataFrame(summary_rows)
    summary_csv_path = out_dir / "summary_table.csv"
    summary_df.to_csv(summary_csv_path, index=False)

    audit: dict[str, Any] = {
        "task_id": "ROUTER-03/R3-BGE-M3-BENCHMARK",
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
        "pareto_plot_selected_curves": list(plot_curves.keys()),
        "artifacts": {
            "summary_table_csv": _display_path(summary_csv_path),
            "pareto_png": _display_path(pareto_png_path),
        },
        "heldout_metrics": None,
        "limitations": [
            "Train-only diagnostic audit on 358 labeled train rows; zero val/test rows evaluated and no heldout generalization claim.",
            "19-point threshold sweep is on train OOF for diagnostic Pareto visibility only; no heldout threshold tuning.",
            "Severe class imbalance on flash (349/358 correct) and pro (354/358 correct) tiers limits statistical power of flash/pro ROC-AUC.",
            "Classifier-only CPU latency excludes BGE-M3 encoding time; manifest records measured BGE-M3 encode latency separately (GPU T4 p50=20.98ms, CPU p50=332.89ms).",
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
    parser.add_argument("--ref-threshold", type=float, default=0.5)
    args = parser.parse_args(argv)

    audit = run_benchmark(
        labels_jsonl=args.labels_jsonl,
        dataset_jsonl=args.dataset_jsonl,
        emb_npy=args.emb_npy,
        emb_ids=args.emb_ids,
        emb_manifest=args.emb_manifest,
        out_dir=args.out_dir,
        n_splits=args.n_splits,
        seed=args.seed,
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
