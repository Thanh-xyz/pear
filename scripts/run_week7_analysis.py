"""Offline Week 7 error-analysis and ablation CLI for report/results/."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.ablation import (
    _default_evaluator,
    plot_ablation_figures,
    run_feature_ablation,
    run_loso_ablation,
    run_price_sensitivity_ablation,
    run_tier_count_ablation,
    run_train_size_ablation,
)
from eval.error_analysis import (
    analyze_non_monotonicity,
    plot_error_analysis_figures,
    routing_confusion_matrix,
    sample_error_cases,
    summarize_route_errors,
)
from scripts.run_heldout_eval import (
    ALLOWED_ROUTERS,
    DEFAULT_DATASET,
    _assert_disjoint_groups,
    _load_assigned_split_df,
    _row_correct,
    _row_cost,
    inspect_split_coverage,
    sha256_file,
)
from src.features import extract_question_features
from src.labeling import TIERS
from src.routers.base import validate_threshold
from src.routers.tfidf import (
    MULTICLASS_LABELS,
    TARGET_COLUMNS,
    TfidfRouter,
    _binary_targets,
    _multiclass_targets_from_correctness,
    _multiclass_targets_from_label,
    _question_list,
)

DEFAULT_OUT_DIR = ROOT / "report/results"
DEFAULT_TRAIN_FRACTIONS = (0.1, 0.25, 0.5, 1.0)
DEFAULT_TIER_THRESHOLDS = (0.1, 0.3, 0.5, 0.7, 0.9)
DEFAULT_PRICE_MULTIPLIERS = (1.0, 0.5, 0.25)
SAMPLE_CSV_COLUMNS = (
    "id",
    "split",
    "source",
    "group_id",
    "question",
    "predicted_tier",
    "label",
    "correct_local",
    "correct_flash",
    "correct_pro",
    "cost_usd_local",
    "cost_usd_flash",
    "cost_usd_pro",
    "review_status",
)
NON_MONOTONIC_CSV_COLUMNS = (
    "id",
    "split",
    "source",
    "group_id",
    "question",
    "non_monotonic_pairs",
    "correct_local",
    "correct_flash",
    "correct_pro",
    "label",
    "review_status",
)
_FIGURE_METADATA = {
    "confusion_matrix": {
        "caption": "Routing confusion matrix (predicted tier vs true label) on evaluation split.",
        "xlabel": "True label",
        "ylabel": "Predicted tier",
    },
    "error_rates_by_source": {
        "caption": "Under-route and over-route error rates (%) grouped by dataset source.",
        "xlabel": "Source",
        "ylabel": "Share of valid pairs (%)",
    },
    "train_size": {
        "caption": "Training group fraction ablation (10%, 25%, 50%, 100%) on held-out evaluation split.",
        "xlabel": "Training group fraction",
        "ylabel": "Score",
    },
    "tier_count": {
        "caption": "Three-tier vs two-tier routing cost savings (USD) across routing thresholds.",
        "xlabel": "Routing threshold τ",
        "ylabel": "Savings from local (USD)",
    },
    "loso": {
        "caption": "Leave-one-source-out cross-source generalization on training split.",
        "xlabel": "Held-out source",
        "ylabel": "Score",
    },
    "price_sensitivity": {
        "caption": "Optimal routing threshold τ under Pro price multipliers.",
        "xlabel": "Pro price multiplier",
        "ylabel": "Optimal threshold τ",
    },
}


def _json_safe(value: Any) -> Any:
    """Convert numpy/pandas values into strict JSON-compatible objects (NaN -> None)."""
    if value is None or value is pd.NA:
        return None
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        num = float(value)
        return num if math.isfinite(num) else None
    if isinstance(value, pd.DataFrame):
        return [_json_safe(rec) for rec in value.to_dict(orient="records")]
    if isinstance(value, Mapping):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return value


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(
        json.dumps(_json_safe(payload), indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def _all_tier_booleans_present(df: pd.DataFrame) -> bool:
    if df.empty:
        return False
    for row in df.to_dict(orient="records"):
        if any(_row_correct(row, tier) is None for tier in TIERS):
            return False
    return True


def _normalize_split_df(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize skipped cascade fields and cost columns without fabricating zeros."""
    rows: list[dict[str, Any]] = []
    for raw in df.to_dict(orient="records"):
        row = dict(raw)
        lbl = row.get("label")
        row["label"] = int(lbl) if lbl in (0, 1, 2, 3) and not isinstance(lbl, bool) else None
        for tier in TIERS:
            row[f"correct_{tier}"] = _row_correct(raw, tier)
            cost_val = _row_cost(raw, tier)
            row[f"cost_usd_{tier}"] = cost_val
            row[f"cost_{tier}"] = cost_val
        rows.append(row)

    frame = pd.DataFrame(rows)
    for col in (*TARGET_COLUMNS, *(f"cost_usd_{t}" for t in TIERS), *(f"cost_{t}" for t in TIERS), "label"):
        if col in frame.columns:
            frame[col] = frame[col].astype(object).where(frame[col].notna(), None)
    return frame


class _RouterAdapter:
    """Thin adapter letting TfidfRouter train cleanly on 3-tier or cascade rows."""

    def __init__(self, *, mode: str, random_state: int) -> None:
        self.mode = mode
        self.router = TfidfRouter(mode=mode, random_state=random_state)

    def fit(self, train_df: pd.DataFrame) -> _RouterAdapter:
        fit_df = (
            train_df[["question", "label"]]
            if self.mode == "multiclass" and not _all_tier_booleans_present(train_df)
            else train_df
        )
        self.router.fit(fit_df)
        return self

    def predict_proba(self, questions: Sequence[str]) -> np.ndarray:
        return self.router.predict_proba(questions)


class _FeatureVariantRouter:
    """Offline feature-ablation router supporting TF-IDF, manual features, and source."""

    def __init__(
        self,
        *,
        mode: str,
        random_state: int,
        use_tfidf: bool,
        use_manual: bool,
        use_source: bool,
    ) -> None:
        if not (use_tfidf or use_manual or use_source):
            raise ValueError("At least one feature group must be enabled")
        self.mode = mode
        self.random_state = int(random_state)
        self.use_tfidf = use_tfidf
        self.use_manual = use_manual
        self.use_source = use_source
        self.uses_source = use_source
        self.tfidf_: Any = None
        self.scaler_: StandardScaler | None = None
        self.source_encoder_: OneHotEncoder | None = None
        self.estimators_: dict[str, Any] | None = None

    def _transform_blocks(
        self,
        questions: Sequence[str],
        sources: Sequence[str] | None = None,
        *,
        fit: bool,
    ) -> sparse.csr_matrix:
        blocks: list[sparse.csr_matrix] = []
        if self.use_tfidf:
            if fit:
                self.tfidf_ = TfidfRouter(mode=self.mode, random_state=self.random_state)._build_vectorizer()
                blocks.append(sparse.csr_matrix(self.tfidf_.fit_transform(questions)))
            else:
                blocks.append(sparse.csr_matrix(self.tfidf_.transform(questions)))
        if self.use_manual:
            manual = extract_question_features(questions).to_numpy(dtype=float)
            if fit:
                self.scaler_ = StandardScaler()
                scaled = self.scaler_.fit_transform(manual)
            else:
                assert self.scaler_ is not None
                scaled = self.scaler_.transform(manual)
            blocks.append(sparse.csr_matrix(scaled))
        if self.use_source:
            if sources is None:
                raise ValueError("Source-aware diagnostic variant requires source labels")
            source_arr = np.asarray([[str(s) if s is not None else "<missing>"] for s in sources], dtype=object)
            if fit:
                self.source_encoder_ = OneHotEncoder(handle_unknown="ignore", sparse_output=True)
                blocks.append(sparse.csr_matrix(self.source_encoder_.fit_transform(source_arr)))
            else:
                assert self.source_encoder_ is not None
                blocks.append(sparse.csr_matrix(self.source_encoder_.transform(source_arr)))
        return sparse.hstack(blocks, format="csr") if len(blocks) > 1 else blocks[0]

    def fit(self, train_df: pd.DataFrame) -> _FeatureVariantRouter:
        questions = _question_list(train_df["question"].tolist())
        sources = (
            train_df["source"].fillna("<missing>").astype(str).tolist()
            if self.use_source
            else None
        )
        features = self._transform_blocks(questions, sources, fit=True)
        if self.mode == "binary":
            estimators: dict[str, Any] = {}
            for tier, col in zip(TIERS, TARGET_COLUMNS):
                target = _binary_targets(train_df[col], col)
                unique = np.unique(target)
                if unique.size == 1:
                    estimators[tier] = float(unique[0])
                else:
                    clf = LogisticRegression(max_iter=1000, random_state=self.random_state)
                    clf.fit(features, target)
                    estimators[tier] = clf
            self.estimators_ = estimators
            return self

        if _all_tier_booleans_present(train_df):
            target = _multiclass_targets_from_correctness(train_df)
        else:
            target = _multiclass_targets_from_label(train_df["label"])
        unique = np.unique(target)
        if unique.size == 1:
            self.estimators_ = {"multiclass": int(unique[0])}
        else:
            clf = LogisticRegression(max_iter=1000, random_state=self.random_state)
            clf.fit(features, target)
            self.estimators_ = {"multiclass": clf}
        return self

    def _predict_from_features(self, features: sparse.csr_matrix, n_rows: int) -> np.ndarray:
        assert self.estimators_ is not None
        if self.mode == "binary":
            scores = []
            for tier in TIERS:
                est = self.estimators_[tier]
                if isinstance(est, float):
                    scores.append(np.full(n_rows, est, dtype=float))
                else:
                    probs = est.predict_proba(features)
                    pos = np.flatnonzero(est.classes_ == 1)
                    scores.append(probs[:, pos[0]] if pos.size else np.zeros(n_rows, dtype=float))
            return np.column_stack(scores).astype(float, copy=False)

        est = self.estimators_["multiclass"]
        class_probs = np.zeros((n_rows, len(MULTICLASS_LABELS)), dtype=float)
        if isinstance(est, int):
            if 0 <= est < len(MULTICLASS_LABELS):
                class_probs[:, est] = 1.0
        else:
            probs = est.predict_proba(features)
            for col_idx, cls_label in enumerate(est.classes_):
                cls_int = int(cls_label)
                if 0 <= cls_int < len(MULTICLASS_LABELS):
                    class_probs[:, cls_int] = probs[:, col_idx]
        p_local = class_probs[:, 0]
        p_flash = class_probs[:, 0] + class_probs[:, 1]
        p_pro = class_probs[:, 0] + class_probs[:, 1] + class_probs[:, 2]
        return np.clip(np.column_stack([p_local, p_flash, p_pro]), 0.0, 1.0).astype(float, copy=False)

    def predict_proba(self, questions: Sequence[str]) -> np.ndarray:
        if self.use_source:
            raise ValueError("Use predict_proba_with_source for source-aware diagnostic variants")
        q_list = _question_list(questions)
        features = self._transform_blocks(q_list, None, fit=False)
        return self._predict_from_features(features, len(q_list))

    def predict_proba_with_source(
        self, questions: Sequence[str], sources: Sequence[str]
    ) -> np.ndarray:
        q_list = _question_list(questions)
        features = self._transform_blocks(q_list, list(sources), fit=False)
        return self._predict_from_features(features, len(q_list))


def _feature_ablation_evaluator(router: Any, frame: pd.DataFrame) -> dict[str, Any]:
    if getattr(router, "uses_source", False):
        sources = frame["source"].fillna("<missing>").astype(str).tolist()

        class _BoundSourceRouter:
            def predict_proba(self, questions: Sequence[str]) -> np.ndarray:
                return router.predict_proba_with_source(questions, sources)

        return _default_evaluator(_BoundSourceRouter(), frame)
    return _default_evaluator(router, frame)


def _predict_choices(probs: np.ndarray, tau: float) -> list[int]:
    eligible = probs >= tau
    return [int(np.argmax(row)) if row.any() else 2 for row in eligible]


def _extract_non_monotonic_cases(
    eval_rows: Sequence[Mapping[str, Any]], non_mono_overall: Mapping[str, Any]
) -> pd.DataFrame:
    pair_keys = (
        ("local_ok_pro_wrong", "local_ok_pro_wrong_ids"),
        ("local_ok_flash_wrong", "local_ok_flash_wrong_ids"),
        ("flash_ok_pro_wrong", "flash_ok_pro_wrong_ids"),
    )
    pairs_by_id: dict[str, list[str]] = {}
    for pair_name, id_key in pair_keys:
        for rid in non_mono_overall.get(id_key, []):
            pairs_by_id.setdefault(str(rid), []).append(pair_name)

    records: list[dict[str, Any]] = []
    for row in eval_rows:
        rid = str(row.get("id", ""))
        if rid not in pairs_by_id:
            continue
        records.append({
            "id": rid,
            "split": row.get("split"),
            "source": row.get("source"),
            "group_id": row.get("group_id"),
            "question": row.get("question"),
            "non_monotonic_pairs": ";".join(pairs_by_id[rid]),
            "correct_local": row.get("correct_local"),
            "correct_flash": row.get("correct_flash"),
            "correct_pro": row.get("correct_pro"),
            "label": row.get("label"),
            "review_status": "not_reviewed",
        })
    return pd.DataFrame(records, columns=list(NON_MONOTONIC_CSV_COLUMNS))


def _samples_frame(rows: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=list(SAMPLE_CSV_COLUMNS))
    frame = pd.DataFrame(rows)
    for col in SAMPLE_CSV_COLUMNS:
        if col not in frame.columns:
            frame[col] = None
    return frame.loc[:, list(SAMPLE_CSV_COLUMNS)]


def _artifact_entry(
    path: Path, out_dir: Path, *, figure_key: str | None = None
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "path": str(path),
        "relative_path": path.relative_to(out_dir).as_posix(),
        "sha256": sha256_file(path),
        "bytes": int(path.stat().st_size),
    }
    if figure_key is not None and figure_key in _FIGURE_METADATA:
        entry.update(_FIGURE_METADATA[figure_key])
    return entry


def _resolve_val_lock(
    val_lock_file: Path | None,
    dataset_sha256: str,
    tau_arg: float | None,
    router_mode_arg: str,
    train_has_all_tier_booleans: bool,
    *,
    test_replay: bool = False,
    seed: int = 42,
) -> tuple[str, float]:
    lock_router_mode: str | None = None
    lock_tau: float | None = None
    if test_replay and val_lock_file is None:
        raise ValueError("test replay requires val_lock_file")
    if val_lock_file is not None:
        if not val_lock_file.is_file():
            raise ValueError(f"val_lock_file not found: {val_lock_file}")
        val_lock = json.loads(val_lock_file.read_text(encoding="utf-8"))
        if not isinstance(val_lock, Mapping):
            raise ValueError("val_lock.json must be a JSON object")
        if val_lock.get("dataset_sha256") != dataset_sha256:
            raise ValueError("val_lock.json dataset_sha256 does not match dataset")
        selected_router = val_lock.get("selected_router")
        if not isinstance(selected_router, str) or selected_router not in ALLOWED_ROUTERS:
            raise ValueError(f"Invalid selected_router in val_lock.json: {selected_router!r}")
        lock_router_mode = "multiclass" if selected_router == "R2_tfidf_multiclass" else "binary"
        lock_tau = validate_threshold(val_lock.get("selected_tau"))
        if test_replay:
            if selected_router not in ("R2_tfidf_binary", "R2_tfidf_multiclass"):
                raise ValueError("selected_router is not supported for exact Week 7 replay")
            if tau_arg is not None and validate_threshold(tau_arg) != lock_tau:
                raise ValueError("tau override conflicts with val lock")
            if router_mode_arg not in ("auto", lock_router_mode):
                raise ValueError("router_mode override conflicts with val lock")
            if lock_router_mode == "binary" and not train_has_all_tier_booleans:
                raise ValueError("locked binary router requires complete 3-tier labels")
            lock_seed = val_lock.get("seed")
            if isinstance(lock_seed, bool) or not isinstance(lock_seed, int):
                raise ValueError("test val lock requires an integer seed (not bool)")
            if isinstance(seed, bool) or not isinstance(seed, int) or lock_seed != seed:
                raise ValueError("seed override conflicts with val lock")

    if router_mode_arg == "auto":
        if lock_router_mode is not None and (
            lock_router_mode == "multiclass" or train_has_all_tier_booleans
        ):
            router_mode = lock_router_mode
        else:
            router_mode = "binary" if train_has_all_tier_booleans else "multiclass"
    else:
        if router_mode_arg == "binary" and not train_has_all_tier_booleans:
            raise ValueError("router_mode='binary' requires complete 3-tier correctness labels")
        router_mode = router_mode_arg

    if tau_arg is not None:
        tau = validate_threshold(tau_arg)
    elif lock_tau is not None:
        tau = lock_tau
    else:
        tau = 0.5
    return router_mode, tau


def run_week7_analysis(
    *,
    dataset_path: Path,
    labels_path: Path,
    eval_split: str = "val",
    out_dir: Path = DEFAULT_OUT_DIR,
    seed: int = 42,
    dry_run: bool = False,
    confirm_test_once: bool = False,
    tau: float | None = None,
    router_mode: str = "auto",
    val_lock_file: Path | None = None,
    n_under: int = 30,
    n_over: int = 20,
) -> tuple[int, dict[str, Any]]:
    """Run Week 7 error analysis and ablations offline; return (exit_code, summary)."""
    if eval_split not in ("val", "test"):
        raise ValueError(f"Unsupported eval_split: {eval_split}")
    if router_mode not in ("auto", "binary", "multiclass"):
        raise ValueError(f"Unsupported router_mode: {router_mode}")

    if eval_split == "test" and not confirm_test_once:
        return 2, {
            "status": "BLOCKED_TEST_GUARD",
            "eval_split": eval_split,
            "dry_run": dry_run,
            "reason": "Evaluating on test split requires --confirm-test-once",
        }

    manifest_path = out_dir / "manifest.json"
    if eval_split == "test" and not dry_run and manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(existing, Mapping) and existing.get("eval_split") == "test":
            return 2, {
                "status": "BLOCKED_TEST_ALREADY_EVALUATED",
                "eval_split": eval_split,
                "dry_run": dry_run,
                "reason": f"Refusing to overwrite existing test manifest at {manifest_path}",
            }

    # Validate the lock before loading labels, fitting, evaluating or writing.
    if eval_split == "test":
        _resolve_val_lock(
            val_lock_file, sha256_file(dataset_path), tau, router_mode, True,
            test_replay=True, seed=seed,
        )

    coverage = inspect_split_coverage(labels_path, dataset_path)
    split_cov = coverage["splits"][eval_split]
    train_cov = coverage["splits"]["train"]
    if (
        train_cov["assigned_rows"] <= 0
        or not split_cov["complete"]
        or coverage["orphan_label_ids_count"] > 0
    ):
        return 2, {
            "status": "BLOCKED_LABELS_INCOMPLETE",
            "eval_split": eval_split,
            "dry_run": dry_run,
            "coverage": coverage,
        }

    train_df = _normalize_split_df(_load_assigned_split_df(labels_path, dataset_path, "train"))
    eval_df = _normalize_split_df(_load_assigned_split_df(labels_path, dataset_path, eval_split))
    _assert_disjoint_groups(train_df, eval_df)

    train_has_all_tier = _all_tier_booleans_present(train_df)
    eval_has_all_tier = _all_tier_booleans_present(eval_df)
    resolved_mode, resolved_tau = _resolve_val_lock(
        val_lock_file,
        coverage["dataset_sha256"],
        tau,
        router_mode,
        train_has_all_tier,
        test_replay=eval_split == "test",
        seed=seed,
    )

    provenance = {
        "evaluation_scope": "heldout_locked_replay" if eval_split == "test" else "validation_diagnostic",
        "effective_tau": resolved_tau,
        "val_lock_sha256": sha256_file(val_lock_file) if val_lock_file is not None else None,
        "val_lock_file": str(val_lock_file) if val_lock_file is not None else None,
        "ablation_scope": "skipped_missing_variant_locks" if eval_split == "test" else "validation_diagnostic",
    }

    router_factory = lambda: _RouterAdapter(mode=resolved_mode, random_state=seed)
    main_router = router_factory().fit(train_df)
    eval_questions = eval_df["question"].tolist()
    eval_probs = main_router.predict_proba(eval_questions)
    predicted_tiers = _predict_choices(eval_probs, resolved_tau)

    eval_with_pred = eval_df.copy()
    eval_with_pred["predicted_tier"] = predicted_tiers
    eval_rows = eval_with_pred.to_dict(orient="records")

    confusion = routing_confusion_matrix(eval_rows)
    route_errors = summarize_route_errors(eval_rows)
    samples = sample_error_cases(eval_rows, n_under=n_under, n_over=n_over, seed=seed)
    non_mono = analyze_non_monotonicity(eval_rows)
    non_mono_observable = bool(
        eval_has_all_tier
        or any(
            row.get("correct_local") is True
            and isinstance(row.get("correct_pro"), (bool, np.bool_))
            for row in eval_rows
        )
    )
    non_mono_note = (
        None
        if non_mono_observable
        else "Non-monotonicity (local_ok_pro_wrong) is unobservable in cascade labels where correct_local=True skips Pro."
    )
    non_mono_cases_df = (
        _extract_non_monotonic_cases(eval_rows, non_mono["overall"])
        if eval_has_all_tier
        else None
    )

    # These variants/curves have no per-variant val lock in the current schema.
    # Never run their evaluators (including hidden Pareto sweeps) on test rows.
    if eval_split == "val":
        train_size_df = run_train_size_ablation(
        train_df,
        eval_df,
        router_factory,
        fractions=DEFAULT_TRAIN_FRACTIONS,
        seed=seed,
    )

        feature_variants = {
        "manual_features_only": lambda: _FeatureVariantRouter(
            mode=resolved_mode, random_state=seed, use_tfidf=False, use_manual=True, use_source=False
        ),
        "text_tfidf_only": router_factory,
        "text_tfidf_plus_manual": lambda: _FeatureVariantRouter(
            mode=resolved_mode, random_state=seed, use_tfidf=True, use_manual=True, use_source=False
        ),
        "text_tfidf_plus_manual_plus_source_diagnostic": lambda: _FeatureVariantRouter(
            mode=resolved_mode, random_state=seed, use_tfidf=True, use_manual=True, use_source=True
        ),
    }
        feature_df = run_feature_ablation(
        train_df, eval_df, feature_variants, evaluator=_feature_ablation_evaluator
    )

        tier_count = run_tier_count_ablation(
        eval_df, eval_probs, thresholds=DEFAULT_TIER_THRESHOLDS
    )
        price_df = run_price_sensitivity_ablation(
        eval_df, eval_probs, pro_price_multipliers=DEFAULT_PRICE_MULTIPLIERS
    )

    loso_df: pd.DataFrame | None = None
    loso_note: str | None = None
    if eval_split == "test":
        loso_note = "All ablations skipped: current val lock lacks per-variant configuration."
    elif train_df["source"].nunique() >= 2:
        try:
            loso_df = run_loso_ablation(train_df, router_factory)
        except ValueError as exc:
            loso_note = str(exc)
    else:
        loso_note = "LOSO skipped: fewer than 2 distinct sources in train split."

    planned_names = [
        "confusion_matrix.csv",
        "confusion_matrix.png",
        "route_errors_by_source.csv",
        "error_rates_by_source.png",
        "error_samples_under_route.csv",
        "error_samples_over_route.csv",
        "non_monotonicity_by_source.csv",
        *(["non_monotonic_cases.csv"] if non_mono_cases_df is not None else []),
        "error_analysis_summary.json",
        "ablation_train_size.csv",
        "ablation_features.csv",
        "ablation_tier_count.csv",
        "ablation_tier_count_three_tier.csv",
        "ablation_tier_count_two_tier.csv",
        *(["ablation_loso.csv", "loso_ablation.png"] if loso_df is not None else []),
        "ablation_price_sensitivity.csv",
        "train_size_ablation.png",
        "tier_count_ablation.png",
        "price_sensitivity_ablation.png",
        "manifest.json",
    ]
    if eval_split == "test":
        planned_names = [name for name in planned_names if not (
            name.startswith("ablation_") or name.endswith("_ablation.png")
        )]

    if dry_run:
        return 0, {
            "status": "DRY_RUN_READY",
            **provenance,
            "dry_run": True,
            "eval_split": eval_split,
            "label_format": coverage["label_format"],
            "router_mode": resolved_mode,
            "tau": resolved_tau,
            "seed": seed,
            "out_dir": str(out_dir),
            "n_train_rows": int(len(train_df)),
            "n_eval_rows": int(len(eval_df)),
            "group_disjoint_verified": True,
            "non_monotonicity_observable": non_mono_observable,
            "non_monotonicity_note": non_mono_note,
            "loso_note": loso_note,
            "planned_files": planned_names,
        }

    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts: dict[str, dict[str, Any]] = {}

    def _save_csv(key: str, filename: str, frame: pd.DataFrame, *, index: bool = False) -> None:
        target = out_dir / filename
        frame.to_csv(target, index=index)
        artifacts[key] = _artifact_entry(target, out_dir)

    _save_csv("confusion_matrix_csv", "confusion_matrix.csv", confusion["matrix"], index=True)
    _save_csv("route_errors_by_source_csv", "route_errors_by_source.csv", route_errors["by_source"])
    _save_csv(
        "error_samples_under_route_csv",
        "error_samples_under_route.csv",
        _samples_frame(samples["under_route"]),
    )
    _save_csv(
        "error_samples_over_route_csv",
        "error_samples_over_route.csv",
        _samples_frame(samples["over_route"]),
    )
    _save_csv(
        "non_monotonicity_by_source_csv",
        "non_monotonicity_by_source.csv",
        non_mono["by_source"],
    )
    if non_mono_cases_df is not None:
        _save_csv("non_monotonic_cases_csv", "non_monotonic_cases.csv", non_mono_cases_df)

    err_summary_path = out_dir / "error_analysis_summary.json"
    _write_json(
        err_summary_path,
        {
            **provenance,
            "confusion": {
                "n_total": confusion["n_total"],
                "n_valid": confusion["n_valid"],
                "n_excluded_unknown": confusion["n_excluded_unknown"],
            },
            "route_errors_overall": route_errors["overall"],
            "non_monotonicity_overall": non_mono["overall"],
            "non_monotonicity_observable": non_mono_observable,
            "non_monotonicity_note": non_mono_note,
        },
    )
    artifacts["error_analysis_summary_json"] = _artifact_entry(err_summary_path, out_dir)

    err_figs = plot_error_analysis_figures(confusion["matrix"], route_errors["by_source"], out_dir)
    for key, fig_path in err_figs.items():
        artifacts[f"{key}_png"] = _artifact_entry(fig_path, out_dir, figure_key=key)

    if eval_split == "val":
        _save_csv("ablation_train_size_csv", "ablation_train_size.csv", train_size_df)
        _save_csv("ablation_features_csv", "ablation_features.csv", feature_df)
        _save_csv("ablation_tier_count_csv", "ablation_tier_count.csv", tier_count["comparison"])
        _save_csv(
        "ablation_tier_count_three_tier_csv",
        "ablation_tier_count_three_tier.csv",
        tier_count["three_tier"],
    )
        _save_csv(
        "ablation_tier_count_two_tier_csv",
        "ablation_tier_count_two_tier.csv",
        tier_count["two_tier"],
    )
    if loso_df is not None:
        _save_csv("ablation_loso_csv", "ablation_loso.csv", loso_df)
    if eval_split == "val":
        _save_csv("ablation_price_sensitivity_csv", "ablation_price_sensitivity.csv", price_df)

    ablation_for_plot: dict[str, pd.DataFrame] = {} if eval_split == "test" else {
        "train_size": train_size_df,
        "tier_count": tier_count["comparison"],
        "price_sensitivity": price_df,
    }
    if loso_df is not None:
        ablation_for_plot["loso"] = loso_df
    ablation_figs = plot_ablation_figures(ablation_for_plot, out_dir)
    for key, fig_path in ablation_figs.items():
        artifacts[f"{key}_ablation_png"] = _artifact_entry(fig_path, out_dir, figure_key=key)

    manifest = {
        **provenance,
        "schema_version": "week7-analysis-v1",
        "status": "COMPLETED",
        "dry_run": False,
        "eval_split": eval_split,
        "dataset_path": str(dataset_path),
        "dataset_sha256": coverage["dataset_sha256"],
        "labels_path": str(labels_path),
        "labels_sha256": coverage["labels_sha256"],
        "label_format": coverage["label_format"],
        "router_mode": resolved_mode,
        "tau": resolved_tau,
        "seed": int(seed),
        "val_lock_file": str(val_lock_file) if val_lock_file is not None else None,
        "group_disjoint_verified": True,
        "n_train_rows": int(len(train_df)),
        "n_eval_rows": int(len(eval_df)),
        "n_train_groups": int(train_df["group_id"].nunique()),
        "n_eval_groups": int(eval_df["group_id"].nunique()),
        "non_monotonicity_observable": non_mono_observable,
        "non_monotonicity_note": non_mono_note,
        "loso_note": loso_note,
        "coverage": coverage,
        "error_analysis_overall": route_errors["overall"],
        "non_monotonicity_overall": non_mono["overall"],
        "artifacts": artifacts,
    }
    _write_json(manifest_path, manifest)

    return 0, {
        "status": "COMPLETED",
        **provenance,
        "dry_run": False,
        "eval_split": eval_split,
        "label_format": coverage["label_format"],
        "out_dir": str(out_dir),
        "manifest_file": str(manifest_path),
        "artifact_count": len(artifacts) + 1,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--eval-split", choices=("val", "test"), default="val")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--tau", type=float, default=None)
    parser.add_argument("--router-mode", choices=("auto", "binary", "multiclass"), default="auto")
    parser.add_argument("--val-lock-file", type=Path, default=None)
    parser.add_argument("--n-under", type=int, default=30)
    parser.add_argument("--n-over", type=int, default=20)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--confirm-test-once", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        rc, report = run_week7_analysis(
            dataset_path=args.dataset,
            labels_path=args.labels,
            eval_split=args.eval_split,
            out_dir=args.out_dir,
            seed=args.seed,
            dry_run=args.dry_run,
            confirm_test_once=args.confirm_test_once,
            tau=args.tau,
            router_mode=args.router_mode,
            val_lock_file=args.val_lock_file,
            n_under=args.n_under,
            n_over=args.n_over,
        )
    except (OSError, ValueError, KeyError) as exc:
        err = {"status": "ERROR", "error": str(exc)}
        print(json.dumps(err, indent=2, sort_keys=True) if args.json else f"ERROR: {exc}")
        return 1

    if args.json:
        print(json.dumps(_json_safe(report), indent=2, sort_keys=True, allow_nan=False))
    else:
        print(f"eval_split={args.eval_split} status={report['status']}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
