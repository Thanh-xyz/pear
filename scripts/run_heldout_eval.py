"""Fail-closed held-out (val/test) evaluation orchestrator and report CSV exporter.

Strictly enforces:
- Split coverage checks before any val/test evaluation (exit 2 when incomplete).
- Zero group_id overlap between train and target split.
- Unknown cost preservation (never coerces None/NaN/'unknown' to 0).
- One-shot frozen test evaluation guarded by --confirm-test-once, --val-lock-file,
  and non-overwrite of existing test_summary.csv.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from time import perf_counter
from typing import Any, Callable, Mapping, Sequence

import numpy as np
import pandas as pd

from eval.benchmark_live import bootstrap_ci
from eval.plots import compute_oracle_baseline, compute_pareto_metrics
from src.labeling import TIERS
from src.metrics import accuracy, total_cost
from src.routers.base import Router, validate_threshold
from src.routers.embed import EmbeddingRouter, load_embedding_cache
from src.routers.rule import RuleRouter
from src.routers.tfidf import TfidfRouter
from src.routers.threshold import CostAwareThresholdRouter, select_threshold_for_target_accuracy
from src.routers.tree import DecisionTreeRouter

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / "data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl"
DEFAULT_THRESHOLD_GRID = tuple(step / 20 for step in range(21))
VALID_SPLITS = ("train", "val", "test")
ALLOWED_ROUTERS = (
    "R1_rule",
    "R1_tree",
    "R2_tfidf_binary",
    "R2_tfidf_multiclass",
    "R3_embed",
    "R7_cost_aware",
)
R3_HEADS = ("logreg", "mlp", "knn")
R7_BASE_ROUTERS = ("auto", "R1_tree", "R2_tfidf_binary", "R2_tfidf_multiclass", "R3_embed")
DEFAULT_R7_TIER_COSTS = (0.0, 0.000192, 0.000399)
_FLOAT_TOL = 1e-12


def sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            stripped = line.strip()
            if stripped:
                rows.append(json.loads(stripped))
    return rows


def _parse_cost(value: Any) -> float | None:
    if value is None or isinstance(value, (bool, np.bool_)):
        return None
    if isinstance(value, str):
        if value.strip().lower() in {"", "unknown", "null", "none", "nan"}:
            return None
        try:
            num = float(value)
        except ValueError:
            return None
        return num if math.isfinite(num) and num >= 0.0 else None
    try:
        if pd.isna(value):
            return None
        num = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return num if math.isfinite(num) and num >= 0.0 else None


def _is_tier_skipped(row: Mapping[str, Any], tier: str) -> bool:
    slot_status = row.get("slot_status")
    if isinstance(slot_status, Mapping) and slot_status.get(tier) == "skipped_cascade":
        return True
    skipped = row.get("skipped")
    if isinstance(skipped, Sequence) and not isinstance(skipped, (str, bytes)) and tier in skipped:
        return True
    if row.get(f"response_status_{tier}") == "skipped_cascade":
        return True
    if row.get(f"correct_{tier}") == "skipped_cascade":
        return True
    if _is_cascade_record(row):
        lbl = row.get("label")
        if lbl in (0, 1, 2, 3) and not isinstance(lbl, bool) and TIERS.index(tier) > int(lbl):
            return True
    return False


def _row_cost(row: Mapping[str, Any], tier: str) -> float | None:
    if _is_tier_skipped(row, tier):
        return None
    key = f"cost_usd_{tier}" if f"cost_usd_{tier}" in row else f"cost_{tier}"
    return _parse_cost(row.get(key))


def _row_correct(row: Mapping[str, Any], tier: str) -> bool | None:
    if _is_tier_skipped(row, tier):
        return None
    val = row.get(f"correct_{tier}")
    if isinstance(val, (bool, np.bool_)):
        return bool(val)
    return None


def _record_status(rec: Mapping[str, Any]) -> Any:
    if "label_status" in rec and rec.get("label_status") is not None:
        return rec.get("label_status")
    return rec.get("status")


def _is_cascade_record(rec: Mapping[str, Any]) -> bool:
    if isinstance(rec.get("slot_status"), Mapping):
        return True
    skipped = rec.get("skipped")
    if isinstance(skipped, Sequence) and not isinstance(skipped, (str, bytes)):
        return True
    if "status" in rec and "label_status" not in rec:
        return True
    for tier in TIERS:
        if rec.get(f"response_status_{tier}") == "skipped_cascade":
            return True
        if rec.get(f"correct_{tier}") == "skipped_cascade":
            return True
    return False


def _is_missing_or_skipped_value(val: Any) -> bool:
    if val is None or val is pd.NA or val == "skipped_cascade":
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    return False


def _has_valid_assigned_booleans(rec: Mapping[str, Any], label: int) -> bool:
    if not _is_cascade_record(rec):
        vals = [_row_correct(rec, tier) for tier in TIERS]
        if any(v is None for v in vals):
            return False
        expected_label = vals.index(True) if True in vals else 3
        return expected_label == label

    slot_status = rec.get("slot_status")
    if "slot_status" in rec and not _is_missing_or_skipped_value(slot_status):
        if not isinstance(slot_status, Mapping):
            return False
        for idx, tier in enumerate(TIERS):
            expected_slot = "complete" if idx <= label else "skipped_cascade"
            if slot_status.get(tier) != expected_slot:
                return False

    skipped = rec.get("skipped")
    if "skipped" in rec and not _is_missing_or_skipped_value(skipped):
        if not isinstance(skipped, Sequence) or isinstance(skipped, (str, bytes)):
            return False
        expected_skipped = list(TIERS[label + 1:])
        if len(skipped) != len(expected_skipped) or set(skipped) != set(expected_skipped):
            return False

    for idx, tier in enumerate(TIERS):
        resp_status = rec.get(f"response_status_{tier}")
        if idx <= label:
            if resp_status == "skipped_cascade":
                return False
            expected_bool = (idx == label)
            if _row_correct(rec, tier) is not expected_bool:
                return False
        else:
            if f"response_status_{tier}" in rec and not _is_missing_or_skipped_value(resp_status):
                return False
            if not _is_missing_or_skipped_value(rec.get(f"correct_{tier}")):
                return False
    return True


def _is_valid_assigned_record(rec: Mapping[str, Any]) -> bool:
    status = _record_status(rec)
    lbl = rec.get("label")
    return (
        status == "assigned"
        and lbl in (0, 1, 2, 3)
        and not isinstance(lbl, bool)
        and _has_valid_assigned_booleans(rec, int(lbl))
    )


def inspect_split_coverage(
    labels_path: Path, dataset_path: Path, allow_labeled_subset: bool = False
) -> dict[str, Any]:
    """Read dataset and labels JSONL files and return exact per-split coverage without leaking test.

    With ``allow_labeled_subset`` a val/test split is ready when every dataset row has a label record
    (none missing/inconsistent) and at least one is assigned; rows left ``unknown`` are excluded and
    their ids are reported (never guessed). Default stays strictly fail-closed.
    """
    dataset_rows = _read_jsonl(dataset_path)
    label_rows = _read_jsonl(labels_path)

    dataset_by_id: dict[str, dict[str, Any]] = {}
    for row in dataset_rows:
        row_id = str(row["id"])
        if row_id in dataset_by_id:
            raise ValueError(f"Duplicate id in dataset: {row_id}")
        dataset_by_id[row_id] = row

    labels_by_id: dict[str, dict[str, Any]] = {}
    for row in label_rows:
        row_id = str(row["id"])
        if row_id in labels_by_id:
            raise ValueError(f"Duplicate id in labels: {row_id}")
        labels_by_id[row_id] = row

    orphan_label_ids = sorted(set(labels_by_id) - set(dataset_by_id))
    splits: dict[str, dict[str, Any]] = {}
    seen_formats: set[str] = set()
    for split in VALID_SPLITS:
        ds_ids = [rid for rid, row in dataset_by_id.items() if row.get("split") == split]
        assigned = 0
        cascade_assigned = 0
        unknown = 0
        missing_in_labels = 0
        inconsistent_assigned = 0
        excluded_unknown_ids: list[str] = []
        label_counts = {"0": 0, "1": 0, "2": 0, "3": 0}
        skipped_tier_counts = {tier: 0 for tier in TIERS}
        for rid in ds_ids:
            rec = labels_by_id.get(rid)
            if rec is None:
                missing_in_labels += 1
                continue
            if rec.get("split") is not None and rec.get("split") != split:
                raise ValueError(f"Split mismatch for id={rid}: dataset={split} labels={rec.get('split')}")
            is_cascade = _is_cascade_record(rec)
            seen_formats.add("cascade" if is_cascade else "3-tier")
            lbl = rec.get("label")
            status = _record_status(rec)
            if status == "assigned":
                if (
                    lbl in (0, 1, 2, 3)
                    and not isinstance(lbl, bool)
                    and _has_valid_assigned_booleans(rec, int(lbl))
                ):
                    assigned += 1
                    label_counts[str(int(lbl))] += 1
                    if is_cascade:
                        cascade_assigned += 1
                        for tier in TIERS[int(lbl) + 1:]:
                            skipped_tier_counts[tier] += 1
                else:
                    inconsistent_assigned += 1
                    unknown += 1
                    excluded_unknown_ids.append(rid)
            else:
                unknown += 1
                excluded_unknown_ids.append(rid)
        splits[split] = {
            "total_dataset_rows": len(ds_ids),
            "assigned_rows": assigned,
            "cascade_assigned_rows": cascade_assigned,
            "unknown_rows": unknown,
            "missing_in_labels": missing_in_labels,
            "inconsistent_assigned_rows": inconsistent_assigned,
            "complete": (
                len(ds_ids) > 0
                and assigned == len(ds_ids)
                and unknown == 0
                and missing_in_labels == 0
                and inconsistent_assigned == 0
            ),
            "label_counts": label_counts,
            "skipped_tier_counts": skipped_tier_counts,
            "labeled_subset_usable": (
                assigned > 0 and missing_in_labels == 0 and inconsistent_assigned == 0
            ),
            "excluded_unknown_ids": sorted(excluded_unknown_ids) if split != "train" else [],
        }

    if not seen_formats:
        label_format = "empty"
    elif len(seen_formats) == 1:
        label_format = next(iter(seen_formats))
    else:
        label_format = "mixed"

    ready_key = "labeled_subset_usable" if allow_labeled_subset else "complete"
    val_ready = bool(splits["train"]["assigned_rows"] > 0 and splits["val"][ready_key] and not orphan_label_ids)
    test_ready = bool(val_ready and splits["test"][ready_key])
    return {
        "dataset_path": str(dataset_path),
        "dataset_sha256": sha256_file(dataset_path),
        "labels_path": str(labels_path),
        "labels_sha256": sha256_file(labels_path),
        "label_format": label_format,
        "orphan_label_ids_count": len(orphan_label_ids),
        "splits": splits,
        "allow_labeled_subset": bool(allow_labeled_subset),
        "val_ready": val_ready,
        "test_ready": test_ready,
    }


def _load_assigned_split_df(labels_path: Path, dataset_path: Path, split: str) -> pd.DataFrame:
    if split not in VALID_SPLITS:
        raise ValueError(f"Invalid split: {split}")
    q_by_id: dict[str, dict[str, Any]] = {}
    for r in _read_jsonl(dataset_path):
        rid = str(r["id"])
        if rid in q_by_id:
            raise ValueError(f"Duplicate id in dataset: {rid}")
        q_by_id[rid] = r

    seen_label_ids: set[str] = set()
    records: list[dict[str, Any]] = []
    for rec in _read_jsonl(labels_path):
        rid = str(rec["id"])
        if rid in seen_label_ids:
            raise ValueError(f"Duplicate id in labels: {rid}")
        seen_label_ids.add(rid)
        ds_row = q_by_id.get(rid)
        if ds_row is None:
            raise ValueError(f"Label id={rid} missing from dataset")
        ds_split = ds_row.get("split")
        rec_split = rec.get("split")
        if rec_split is not None and rec_split != ds_split:
            raise ValueError(f"Split mismatch for id={rid}: dataset={ds_split} labels={rec_split}")
        effective_split = rec_split if rec_split is not None else ds_split
        if effective_split != split or not _is_valid_assigned_record(rec):
            continue
        merged = dict(rec)
        merged["id"] = rid
        merged["split"] = str(effective_split)
        merged["question"] = str(ds_row.get("question") or "")
        merged["group_id"] = str(rec.get("group_id") or ds_row.get("group_id") or "")
        merged["source"] = str(rec.get("source") or ds_row.get("source") or "")
        records.append(merged)
    return pd.DataFrame(records)


def _assert_disjoint_groups(train_df: pd.DataFrame, target_df: pd.DataFrame) -> None:
    if train_df.empty or target_df.empty:
        raise ValueError("Train and target DataFrames must be nonempty")
    train_groups = set(train_df["group_id"].astype(str))
    target_groups = set(target_df["group_id"].astype(str))
    if "" in train_groups or "" in target_groups:
        raise ValueError("Missing group_id in train or target split")
    overlap = sorted(train_groups & target_groups)
    if overlap:
        raise ValueError(f"Train/target group overlap detected ({len(overlap)} groups): {overlap[:3]}")


def _evaluate_choices(
    df: pd.DataFrame,
    choices: Sequence[int],
    *,
    name: str,
    seed: int = 42,
    n_bootstrap: int = 500,
) -> dict[str, Any]:
    rows = df.to_dict(orient="records")
    correct_vals: list[bool | None] = []
    cost_vals: list[float | None] = []
    tier_counts = [0, 0, 0]
    for row, tier_idx in zip(rows, choices):
        idx = int(tier_idx)
        tier_counts[idx] += 1
        tier_name = TIERS[idx]
        correct_vals.append(_row_correct(row, tier_name))
        cost_vals.append(_row_cost(row, tier_name))

    n = len(rows)
    correct_observed = sum(1 for v in correct_vals if v is not None)
    correct_missing = n - correct_observed
    cost_observed = sum(1 for c in cost_vals if c is not None)
    cost_missing = n - cost_observed

    if n == 0 or correct_missing > 0:
        acc = None
        ci_low, ci_high = None, None
    else:
        acc_list = [1.0 if v else 0.0 for v in correct_vals]
        acc = float(accuracy(correct_vals))
        ci_low, ci_high = bootstrap_ci(acc_list, stat_fn=np.mean, n_bootstrap=n_bootstrap, seed=seed)

    if n == 0 or cost_missing > 0:
        tot_cost = None
        mean_cost = None
    else:
        tot_cost = float(total_cost(cost_vals))
        mean_cost = float(tot_cost / n)

    note = "missing_tier_observations" if (correct_missing > 0 or cost_missing > 0) else None
    return {
        "system": name,
        "n_rows": n,
        "correct_observed": correct_observed,
        "correct_missing": correct_missing,
        "cost_observed": cost_observed,
        "cost_missing": cost_missing,
        "accuracy": acc,
        "accuracy_ci_low": ci_low,
        "accuracy_ci_high": ci_high,
        "total_cost_usd": tot_cost,
        "mean_cost_usd": mean_cost,
        "pct_local": 100.0 * tier_counts[0] / n if n else None,
        "pct_flash": 100.0 * tier_counts[1] / n if n else None,
        "pct_pro": 100.0 * tier_counts[2] / n if n else None,
        "evaluation_note": note,
    }


def _choices_from_probs(probs: np.ndarray, tau: float) -> list[int]:
    choices: list[int] = []
    for row in probs:
        if float(row[0]) >= tau:
            choices.append(0)
        elif float(row[1]) >= tau:
            choices.append(1)
        else:
            choices.append(2)
    return choices


def _sweep_router(df: pd.DataFrame, router: Router, thresholds: Sequence[float]) -> pd.DataFrame:
    questions = df["question"].tolist()
    sweep_rows: list[dict[str, Any]] = []
    if isinstance(router, RuleRouter):
        fixed_choices = router.route(questions, float(thresholds[0]))
        for tau in thresholds:
            tau_val = validate_threshold(tau)
            res = _evaluate_choices(df, fixed_choices, name="sweep", n_bootstrap=10)
            sweep_rows.append({
                "threshold": tau_val,
                "accuracy": res["accuracy"],
                "cost_usd": res["total_cost_usd"],
            })
        return pd.DataFrame(sweep_rows)

    probs = np.asarray(router.predict_proba(questions), dtype=float)
    if isinstance(router, CostAwareThresholdRouter):
        for lam in thresholds:
            lam_val = validate_threshold(lam)
            utilities = probs - lam_val * router.normalized_costs[None, :]
            choices = [int(np.argmax(row)) for row in utilities]
            res = _evaluate_choices(df, choices, name="sweep", n_bootstrap=10)
            sweep_rows.append({
                "threshold": lam_val,
                "accuracy": res["accuracy"],
                "cost_usd": res["total_cost_usd"],
            })
        return pd.DataFrame(sweep_rows)

    for tau in thresholds:
        tau_val = validate_threshold(tau)
        res = _evaluate_choices(df, _choices_from_probs(probs, tau_val), name="sweep", n_bootstrap=10)
        sweep_rows.append({
            "threshold": tau_val,
            "accuracy": res["accuracy"],
            "cost_usd": res["total_cost_usd"],
        })
    return pd.DataFrame(sweep_rows)


def _measure_router_latency_ms(
    router: Router,
    questions: Sequence[str],
    threshold: float,
) -> float | None:
    q_list = list(questions)
    if not q_list:
        return None
    timings_ms = np.empty(len(q_list), dtype=float)
    for idx, question in enumerate(q_list):
        started = perf_counter()
        list(router.route([question], threshold))
        elapsed_ms = (perf_counter() - started) * 1000.0
        if not math.isfinite(elapsed_ms) or elapsed_ms < 0.0:
            raise ValueError("Invalid measured router latency")
        timings_ms[idx] = elapsed_ms
    return float(np.percentile(timings_ms, 50))


def _derive_train_tier_costs(train_df: pd.DataFrame) -> tuple[float, float, float]:
    rows = train_df.to_dict(orient="records")
    means: list[float] = []
    for tier in TIERS:
        vals = [c for c in (_row_cost(row, tier) for row in rows) if c is not None]
        if not vals:
            return DEFAULT_R7_TIER_COSTS
        means.append(float(np.mean(vals)))
    if max(means) <= 0.0:
        return DEFAULT_R7_TIER_COSTS
    return (means[0], means[1], means[2])


def _resolve_embedding_source(
    *,
    train_df: pd.DataFrame,
    target_df: pd.DataFrame,
    embed_encoder: Callable[[Sequence[str]], np.ndarray] | None,
    embedding_cache: Mapping[str, np.ndarray] | None,
    embeddings_path: Path | None,
    embedding_ids_path: Path | None,
) -> dict[str, np.ndarray] | None:
    if embedding_cache is not None:
        resolved = {str(k): np.asarray(v, dtype=np.float64) for k, v in embedding_cache.items()}
        for df_part in (train_df, target_df):
            for row_id, question in zip(df_part["id"].astype(str).tolist(), df_part["question"].tolist()):
                if question not in resolved and row_id in embedding_cache:
                    resolved[question] = np.asarray(embedding_cache[row_id], dtype=np.float64)
        return resolved

    if embeddings_path is None:
        return None

    ids_path = embedding_ids_path or embeddings_path.with_name(embeddings_path.stem + "_ids.json")
    raw_cache = load_embedding_cache(embeddings_path, ids_path)
    resolved = {}
    for df_part in (train_df, target_df):
        for row_id, question in zip(df_part["id"].astype(str).tolist(), df_part["question"].tolist()):
            if row_id in raw_cache:
                resolved[question] = raw_cache[row_id]
            elif question in raw_cache:
                resolved[question] = raw_cache[question]
    if embed_encoder is None:
        missing = [
            q
            for df_part in (train_df, target_df)
            for q in df_part["question"].tolist()
            if q not in resolved
        ]
        if missing:
            raise ValueError(f"Questions missing from embedding cache ({len(missing)}): {missing[:3]}")
    return resolved


def _build_router_for_name(
    router_name: str,
    *,
    train_has_all_tier_booleans: bool,
    seed: int,
    r3_head: str,
    embed_encoder: Callable[[Sequence[str]], np.ndarray] | None,
    resolved_cache: Mapping[str, np.ndarray] | None,
    r7_base_router: str,
    r7_tier_costs: tuple[float, float, float],
) -> tuple[Router | None, str | None, bool]:
    has_embed_source = embed_encoder is not None or resolved_cache is not None

    if router_name == "R1_rule":
        return RuleRouter(), None, False

    if router_name == "R1_tree":
        if not train_has_all_tier_booleans:
            return None, "unavailable_in_cascade_requires_all_tier_correctness", True
        return DecisionTreeRouter(max_depth=4, random_state=seed), None, True

    if router_name == "R2_tfidf_binary":
        if not train_has_all_tier_booleans:
            return None, "unavailable_in_cascade_requires_all_tier_correctness", True
        return TfidfRouter(mode="binary", random_state=seed), None, True

    if router_name == "R2_tfidf_multiclass":
        return TfidfRouter(mode="multiclass", random_state=seed), None, False

    if router_name == "R3_embed":
        if not train_has_all_tier_booleans:
            return None, "unavailable_in_cascade_requires_all_tier_correctness", True
        if not has_embed_source:
            return None, "unavailable_requires_embedding_cache_or_encoder", True
        return (
            EmbeddingRouter(
                head=r3_head,
                encoder=embed_encoder,
                embedding_cache=resolved_cache,
                random_state=seed,
            ),
            None,
            True,
        )

    if router_name == "R7_cost_aware":
        effective_base = (
            ("R2_tfidf_binary" if train_has_all_tier_booleans else "R2_tfidf_multiclass")
            if r7_base_router == "auto"
            else r7_base_router
        )
        base_router, unavail_reason, base_needs_all = _build_router_for_name(
            effective_base,
            train_has_all_tier_booleans=train_has_all_tier_booleans,
            seed=seed,
            r3_head=r3_head,
            embed_encoder=embed_encoder,
            resolved_cache=resolved_cache,
            r7_base_router="auto",
            r7_tier_costs=r7_tier_costs,
        )
        if base_router is None:
            return None, unavail_reason, base_needs_all
        return CostAwareThresholdRouter(base_router, tier_costs=r7_tier_costs), None, base_needs_all

    raise ValueError(f"Unsupported router: {router_name!r}")


def _is_better_candidate(candidate: Mapping[str, Any], current_best: Mapping[str, Any] | None) -> bool:
    if current_best is None:
        return True
    cand_apgr = candidate.get("apgr")
    best_apgr = current_best.get("apgr")
    if cand_apgr is not None:
        if best_apgr is None:
            return True
        return float(cand_apgr) > float(best_apgr)
    if best_apgr is not None:
        return False
    if candidate.get("system") == "R2_tfidf_multiclass" and current_best.get("system") != "R2_tfidf_multiclass":
        return True
    return False


def _oracle_choice_for_row(row: Mapping[str, Any]) -> int | None:
    c_local = _row_correct(row, "local")
    c_flash = _row_correct(row, "flash")
    c_pro = _row_correct(row, "pro")
    if _is_cascade_record(row):
        # Cascade stops at the first correct tier; verify suffix tiers > chosen are unexecuted
        # and prefix tiers <= chosen are observed before certifying Oracle B*.
        if c_local is True and c_flash is None and c_pro is None:
            return 0
        if c_local is False and c_flash is True and c_pro is None:
            return 1
        if c_local is False and c_flash is False and c_pro is True:
            return 2
        if c_local is False and c_flash is False and c_pro is False:
            return 0
        return None
    if c_local is None or c_flash is None or c_pro is None:
        return None
    if c_local:
        return 0
    if c_flash:
        return 1
    if c_pro:
        return 2
    return 0


def _baseline_rows_and_oracle(df: pd.DataFrame, *, seed: int, n_bootstrap: int) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    n = len(df)
    b0 = _evaluate_choices(df, [0] * n, name="B0_local", seed=seed, n_bootstrap=n_bootstrap)
    b1 = _evaluate_choices(df, [1] * n, name="B1_flash", seed=seed, n_bootstrap=n_bootstrap)
    b2 = _evaluate_choices(df, [2] * n, name="B2_pro", seed=seed, n_bootstrap=n_bootstrap)

    # Oracle B*: cheapest correct tier, fallback to local (0) when all wrong;
    # if any row lacks required observed correctness, Oracle cannot be certified.
    oracle_choices: list[int] = []
    oracle_incomplete = False
    oracle_correct_observed = 0
    oracle_cost_observed = 0
    for row in df.to_dict(orient="records"):
        chosen = _oracle_choice_for_row(row)
        if chosen is None:
            oracle_incomplete = True
            oracle_choices.append(0)
        else:
            oracle_correct_observed += 1
            if _row_cost(row, TIERS[chosen]) is not None:
                oracle_cost_observed += 1
            oracle_choices.append(chosen)
    b_star = _evaluate_choices(df, oracle_choices, name="B_star_oracle", seed=seed, n_bootstrap=n_bootstrap)
    if oracle_incomplete:
        b_star.update({
            "correct_observed": oracle_correct_observed,
            "correct_missing": n - oracle_correct_observed,
            "cost_observed": oracle_cost_observed,
            "cost_missing": n - oracle_cost_observed,
            "accuracy": None,
            "accuracy_ci_low": None,
            "accuracy_ci_high": None,
            "total_cost_usd": None,
            "mean_cost_usd": None,
            "pct_local": None,
            "pct_flash": None,
            "pct_pro": None,
            "evaluation_note": "missing_required_tier_correctness",
        })

    baselines = {
        "B0_local": {"accuracy": b0["accuracy"], "cost_usd": b0["total_cost_usd"]},
        "B1_flash": {"accuracy": b1["accuracy"], "cost_usd": b1["total_cost_usd"]},
        "B2_pro": {"accuracy": b2["accuracy"], "cost_usd": b2["total_cost_usd"]},
    }
    return [b0, b1, b2, b_star], baselines


def _pareto_or_empty(sweep_df: pd.DataFrame, baselines: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    b0_cost = baselines["B0_local"]["cost_usd"]
    b2_cost = baselines["B2_pro"]["cost_usd"]
    if (
        b0_cost is None
        or b2_cost is None
        or float(b2_cost) <= 0.0
        or sweep_df[["accuracy", "cost_usd"]].isna().any().any()
    ):
        return {"apgr": None, "cpt_50": None, "cpt_80": None, "acc_at_30pct_b2_cost": None}
    pareto = compute_pareto_metrics(sweep_df, baselines)
    return {
        "apgr": pareto.get("apgr"),
        "cpt_50": pareto.get("cpt_50"),
        "cpt_80": pareto.get("cpt_80"),
        "acc_at_30pct_b2_cost": pareto.get("acc_at_30pct_b2_cost"),
    }


def _select_tau(
    sweep_df: pd.DataFrame,
    b2_accuracy: float | None,
    target_ratio: float = 0.95,
) -> tuple[float, str, bool]:
    if (
        b2_accuracy is None
        or not math.isfinite(float(b2_accuracy))
        or sweep_df[["accuracy", "cost_usd"]].isna().any().any()
    ):
        return 0.5, "fallback_default_missing_b2_or_nan_sweep", True
    selected = select_threshold_for_target_accuracy(
        sweep_df,
        target_accuracy=target_ratio * b2_accuracy - _FLOAT_TOL,
    )
    if selected is None or selected.get("threshold") is None:
        return 1.0, "fallback_max_tau_no_threshold_met_target", True
    return float(selected["threshold"]), "target_accuracy_met", False


def run_heldout_eval(
    *,
    mode: str,
    labels_path: Path,
    dataset_path: Path,
    output_dir: Path | None = None,
    val_lock_file: Path | None = None,
    confirm_test_once: bool = False,
    seed: int = 42,
    n_bootstrap: int = 500,
    embed_encoder: Callable[[Sequence[str]], np.ndarray] | None = None,
    embedding_cache: Mapping[str, np.ndarray] | None = None,
    embeddings_path: Path | None = None,
    embedding_ids_path: Path | None = None,
    r3_head: str = "logreg",
    r7_base_router: str = "auto",
    measure_latency: bool = True,
    allow_labeled_subset: bool = False,
) -> tuple[int, dict[str, Any]]:
    """Run fail-closed held-out evaluation and return (exit_code, report_dict)."""
    if mode not in ("check", "val", "test"):
        raise ValueError(f"Unsupported mode: {mode}")
    if r3_head not in R3_HEADS:
        raise ValueError(f"Unsupported r3_head: {r3_head!r}")
    if r7_base_router not in R7_BASE_ROUTERS:
        raise ValueError(f"Unsupported r7_base_router: {r7_base_router!r}")

    coverage = inspect_split_coverage(labels_path, dataset_path, allow_labeled_subset)

    if mode == "check":
        ready = coverage["val_ready"] and coverage["test_ready"]
        return (0 if ready else 2), {
            "mode": "check",
            "status": "READY" if ready else "LABELS_INCOMPLETE",
            "coverage": coverage,
        }

    if output_dir is None:
        raise ValueError("output_dir is required for val/test modes")

    if mode == "val":
        if not coverage["val_ready"]:
            return 2, {
                "mode": "val",
                "status": "BLOCKED_VAL_LABELS_INCOMPLETE",
                "coverage": coverage,
            }
        train_df = _load_assigned_split_df(labels_path, dataset_path, "train")
        val_df = _load_assigned_split_df(labels_path, dataset_path, "val")
        _assert_disjoint_groups(train_df, val_df)

        resolved_cache = _resolve_embedding_source(
            train_df=train_df,
            target_df=val_df,
            embed_encoder=embed_encoder,
            embedding_cache=embedding_cache,
            embeddings_path=embeddings_path,
            embedding_ids_path=embedding_ids_path,
        )
        r7_tier_costs = _derive_train_tier_costs(train_df)
        effective_r7_base = (
            ("R2_tfidf_binary" if all(
                all(_row_correct(row, tier) is not None for tier in TIERS)
                for row in train_df.to_dict(orient="records")
            ) else "R2_tfidf_multiclass")
            if r7_base_router == "auto"
            else r7_base_router
        )

        summary_rows, baselines = _baseline_rows_and_oracle(val_df, seed=seed, n_bootstrap=n_bootstrap)
        for row in summary_rows:
            row.update({
                "selected_tau": None,
                "tau_selection_reason": None,
                "tau_fallback_used": None,
                "apgr": None,
                "cpt_50": None,
                "cpt_80": None,
                "acc_at_30pct_b2_cost": None,
                "router_latency_ms_p50": None,
            })

        train_has_all_tier_booleans = all(
            all(_row_correct(row, tier) is not None for tier in TIERS)
            for row in train_df.to_dict(orient="records")
        )
        val_questions = val_df["question"].tolist()
        best_candidate: dict[str, Any] | None = None
        for router_name in ALLOWED_ROUTERS:
            router, unavail_reason, _ = _build_router_for_name(
                router_name,
                train_has_all_tier_booleans=train_has_all_tier_booleans,
                seed=seed,
                r3_head=r3_head,
                embed_encoder=embed_encoder,
                resolved_cache=resolved_cache,
                r7_base_router=r7_base_router,
                r7_tier_costs=r7_tier_costs,
            )
            if router is None:
                n_val = len(val_df)
                summary_rows.append({
                    "system": router_name,
                    "n_rows": n_val,
                    "correct_observed": 0,
                    "correct_missing": n_val,
                    "cost_observed": 0,
                    "cost_missing": n_val,
                    "accuracy": None,
                    "accuracy_ci_low": None,
                    "accuracy_ci_high": None,
                    "total_cost_usd": None,
                    "mean_cost_usd": None,
                    "pct_local": None,
                    "pct_flash": None,
                    "pct_pro": None,
                    "evaluation_note": unavail_reason,
                    "selected_tau": None,
                    "tau_selection_reason": None,
                    "tau_fallback_used": None,
                    "apgr": None,
                    "cpt_50": None,
                    "cpt_80": None,
                    "acc_at_30pct_b2_cost": None,
                    "router_latency_ms_p50": None,
                })
                continue

            fit_df = train_df if train_has_all_tier_booleans else train_df[["question", "label"]]
            if not isinstance(router, RuleRouter):
                router.fit(fit_df)
            sweep_df = _sweep_router(val_df, router, DEFAULT_THRESHOLD_GRID)
            pareto = _pareto_or_empty(sweep_df, baselines)
            tau_star, tau_reason, tau_fallback = _select_tau(sweep_df, baselines["B2_pro"]["accuracy"])
            selected_choices = router.route(val_questions, tau_star)
            metrics = _evaluate_choices(
                val_df, selected_choices, name=router_name, seed=seed, n_bootstrap=n_bootstrap
            )
            latency_p50_ms = (
                _measure_router_latency_ms(router, val_questions, tau_star)
                if measure_latency
                else None
            )
            metrics.update({
                "selected_tau": tau_star,
                "tau_selection_reason": tau_reason,
                "tau_fallback_used": tau_fallback,
                **pareto,
                "router_latency_ms_p50": latency_p50_ms,
            })
            summary_rows.append(metrics)
            if _is_better_candidate(metrics, best_candidate):
                best_candidate = metrics

        output_dir.mkdir(parents=True, exist_ok=True)
        val_csv = output_dir / "val_summary.csv"
        pd.DataFrame(summary_rows).to_csv(val_csv, index=False)

        assert best_candidate is not None
        val_lock: dict[str, Any] = {
            "selected_router": best_candidate["system"],
            "selected_tau": best_candidate["selected_tau"],
            "tau_selection_reason": best_candidate["tau_selection_reason"],
            "tau_fallback_used": best_candidate["tau_fallback_used"],
            "seed": seed,
            "label_format": coverage["label_format"],
            "dataset_sha256": coverage["dataset_sha256"],
            "labels_sha256": coverage["labels_sha256"],
            "allow_labeled_subset": bool(allow_labeled_subset),
            "excluded_unknown_counts": {
                split: len(coverage["splits"][split]["excluded_unknown_ids"]) for split in ("val", "test")
            },
            "excluded_unknown_ids_sha256": sha256(
                json.dumps(
                    {split: coverage["splits"][split]["excluded_unknown_ids"] for split in ("val", "test")},
                    sort_keys=True,
                ).encode()
            ).hexdigest(),
            "val_summary_csv": str(val_csv),
            "val_summary_sha256": sha256_file(val_csv),
        }
        if best_candidate["system"] == "R3_embed" or (
            best_candidate["system"] == "R7_cost_aware" and effective_r7_base == "R3_embed"
        ):
            val_lock["r3_head"] = r3_head
        if best_candidate["system"] == "R7_cost_aware":
            val_lock["r7_base_router"] = effective_r7_base
            val_lock["r7_tier_costs"] = list(r7_tier_costs)
        lock_path = output_dir / "val_lock.json"
        lock_path.write_text(json.dumps(val_lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return 0, {
            "mode": "val",
            "status": "COMPLETED",
            "val_summary_csv": str(val_csv),
            "val_lock_file": str(lock_path),
            "val_lock": val_lock,
            "coverage": coverage,
        }

    # mode == "test"
    if not confirm_test_once or val_lock_file is None or not val_lock_file.is_file():
        return 2, {
            "mode": "test",
            "status": "BLOCKED_TEST_GUARD",
            "reason": "Test evaluation requires --confirm-test-once and an existing --val-lock-file",
            "coverage": coverage,
        }
    if not coverage["test_ready"]:
        return 2, {
            "mode": "test",
            "status": "BLOCKED_TEST_LABELS_INCOMPLETE",
            "coverage": coverage,
        }
    test_csv = output_dir / "test_summary.csv"
    if test_csv.exists():
        return 2, {
            "mode": "test",
            "status": "BLOCKED_TEST_ALREADY_EVALUATED",
            "reason": f"Refusing to overwrite existing {test_csv}; test set may only be evaluated once",
            "coverage": coverage,
        }

    val_lock = json.loads(val_lock_file.read_text(encoding="utf-8"))
    if not isinstance(val_lock, Mapping):
        return 2, {
            "mode": "test",
            "status": "BLOCKED_INVALID_VAL_LOCK",
            "reason": "val_lock.json must be a JSON object",
            "coverage": coverage,
        }
    if val_lock.get("dataset_sha256") != coverage["dataset_sha256"]:
        return 2, {
            "mode": "test",
            "status": "BLOCKED_VAL_LOCK_MISMATCH",
            "reason": "val_lock.json dataset_sha256 does not match current dataset",
            "coverage": coverage,
        }
    lock_labels_sha = val_lock.get("labels_sha256")
    if (lock_labels_sha is not None and lock_labels_sha != coverage["labels_sha256"]) or bool(
        val_lock.get("allow_labeled_subset", False)
    ) != bool(allow_labeled_subset):
        return 2, {
            "mode": "test",
            "status": "BLOCKED_VAL_LOCK_MISMATCH",
            "reason": "val_lock.json labels_sha256 or allow_labeled_subset does not match this run",
            "coverage": coverage,
        }
    selected_name = val_lock.get("selected_router")
    raw_tau = val_lock.get("selected_tau")
    if (
        not isinstance(selected_name, str)
        or selected_name not in ALLOWED_ROUTERS
        or isinstance(raw_tau, (bool, np.bool_))
        or not isinstance(raw_tau, (int, float))
        or not math.isfinite(float(raw_tau))
        or not (0.0 <= float(raw_tau) <= 1.0)
    ):
        return 2, {
            "mode": "test",
            "status": "BLOCKED_INVALID_VAL_LOCK",
            "reason": f"Invalid selected_router={selected_name!r} or selected_tau={raw_tau!r} in val_lock.json",
            "coverage": coverage,
        }
    selected_tau = float(raw_tau)

    effective_r3_head = val_lock.get("r3_head", r3_head)
    if effective_r3_head not in R3_HEADS:
        return 2, {
            "mode": "test",
            "status": "BLOCKED_INVALID_VAL_LOCK",
            "reason": f"Invalid r3_head={effective_r3_head!r} in val_lock.json",
            "coverage": coverage,
        }
    effective_r7_base_arg = (
        val_lock["r7_base_router"]
        if r7_base_router == "auto" and isinstance(val_lock.get("r7_base_router"), str)
        else r7_base_router
    )
    if effective_r7_base_arg not in R7_BASE_ROUTERS:
        return 2, {
            "mode": "test",
            "status": "BLOCKED_INVALID_VAL_LOCK",
            "reason": f"Invalid r7_base_router={effective_r7_base_arg!r} in val_lock.json",
            "coverage": coverage,
        }

    train_df = _load_assigned_split_df(labels_path, dataset_path, "train")
    test_df = _load_assigned_split_df(labels_path, dataset_path, "test")
    _assert_disjoint_groups(train_df, test_df)

    train_has_all_tier_booleans = all(
        all(_row_correct(row, tier) is not None for tier in TIERS)
        for row in train_df.to_dict(orient="records")
    )
    resolved_cache = _resolve_embedding_source(
        train_df=train_df,
        target_df=test_df,
        embed_encoder=embed_encoder,
        embedding_cache=embedding_cache,
        embeddings_path=embeddings_path,
        embedding_ids_path=embedding_ids_path,
    )
    raw_lock_costs = val_lock.get("r7_tier_costs")
    if (
        isinstance(raw_lock_costs, Sequence)
        and not isinstance(raw_lock_costs, (str, bytes))
        and len(raw_lock_costs) == 3
        and all(
            not isinstance(c, (bool, np.bool_))
            and isinstance(c, (int, float))
            and math.isfinite(float(c))
            and float(c) >= 0.0
            for c in raw_lock_costs
        )
        and max(float(c) for c in raw_lock_costs) > 0.0
    ):
        r7_tier_costs = (float(raw_lock_costs[0]), float(raw_lock_costs[1]), float(raw_lock_costs[2]))
    else:
        r7_tier_costs = _derive_train_tier_costs(train_df)

    router, unavail_reason, _ = _build_router_for_name(
        selected_name,
        train_has_all_tier_booleans=train_has_all_tier_booleans,
        seed=seed,
        r3_head=effective_r3_head,
        embed_encoder=embed_encoder,
        resolved_cache=resolved_cache,
        r7_base_router=effective_r7_base_arg,
        r7_tier_costs=r7_tier_costs,
    )
    if router is None:
        return 2, {
            "mode": "test",
            "status": "BLOCKED_INCOMPATIBLE_ROUTER",
            "reason": f"{selected_name} is incompatible or missing prerequisites ({unavail_reason})",
            "coverage": coverage,
        }

    summary_rows, baselines = _baseline_rows_and_oracle(test_df, seed=seed, n_bootstrap=n_bootstrap)
    for row in summary_rows:
        row.update({
            "selected_tau": None,
            "apgr": None,
            "cpt_50": None,
            "cpt_80": None,
            "acc_at_30pct_b2_cost": None,
            "router_latency_ms_p50": None,
        })

    test_questions = test_df["question"].tolist()
    fit_df = train_df if train_has_all_tier_booleans else train_df[["question", "label"]]
    if not isinstance(router, RuleRouter):
        router.fit(fit_df)
    sweep_df = _sweep_router(test_df, router, DEFAULT_THRESHOLD_GRID)
    pareto = _pareto_or_empty(sweep_df, baselines)
    selected_choices = router.route(test_questions, selected_tau)
    test_metrics = _evaluate_choices(
        test_df, selected_choices, name=selected_name, seed=seed, n_bootstrap=n_bootstrap
    )
    latency_p50_ms = (
        _measure_router_latency_ms(router, test_questions, selected_tau)
        if measure_latency
        else None
    )
    test_metrics.update({
        "selected_tau": selected_tau,
        **pareto,
        "router_latency_ms_p50": latency_p50_ms,
    })
    summary_rows.append(test_metrics)

    output_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(summary_rows).to_csv(test_csv, index=False)
    manifest = {
        "mode": "test",
        "selected_router": selected_name,
        "selected_tau": selected_tau,
        "seed": seed,
        "label_format": coverage["label_format"],
        "dataset_sha256": coverage["dataset_sha256"],
        "labels_sha256": coverage["labels_sha256"],
        "val_lock_sha256": sha256_file(val_lock_file),
        "test_summary_csv": str(test_csv),
        "test_summary_sha256": sha256_file(test_csv),
        "cost_basis": "modeled_non_billed",
    }
    manifest_path = output_dir / "test_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0, {
        "mode": "test",
        "status": "COMPLETED",
        "test_summary_csv": str(test_csv),
        "test_manifest_file": str(manifest_path),
        "manifest": manifest,
        "coverage": coverage,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("check", "val", "test"), default="check")
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--val-lock-file", type=Path, default=None)
    parser.add_argument("--confirm-test-once", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--n-bootstrap", type=int, default=500)
    parser.add_argument("--embeddings", type=Path, default=None)
    parser.add_argument("--embedding-ids", type=Path, default=None)
    parser.add_argument("--r3-head", choices=R3_HEADS, default="logreg")
    parser.add_argument("--r7-base-router", choices=R7_BASE_ROUTERS, default="auto")
    parser.add_argument("--no-measure-latency", action="store_true")
    parser.add_argument(
        "--allow-labeled-subset",
        action="store_true",
        help="evaluate val/test on assigned rows only; unknown rows are excluded and reported, never guessed",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        rc, report = run_heldout_eval(
            mode=args.mode,
            labels_path=args.labels,
            dataset_path=args.dataset,
            output_dir=args.output_dir,
            val_lock_file=args.val_lock_file,
            confirm_test_once=args.confirm_test_once,
            seed=args.seed,
            n_bootstrap=args.n_bootstrap,
            embeddings_path=args.embeddings,
            embedding_ids_path=args.embedding_ids,
            r3_head=args.r3_head,
            r7_base_router=args.r7_base_router,
            measure_latency=not args.no_measure_latency,
            allow_labeled_subset=args.allow_labeled_subset,
        )
    except (OSError, ValueError, KeyError) as exc:
        err = {"status": "ERROR", "error": str(exc)}
        print(json.dumps(err, indent=2, sort_keys=True) if args.json else f"ERROR: {exc}")
        return 1

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"mode={report['mode']} status={report['status']}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
