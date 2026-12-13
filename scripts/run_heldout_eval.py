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
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

from eval.benchmark_live import bootstrap_ci
from eval.plots import compute_oracle_baseline, compute_pareto_metrics
from src.labeling import TIERS
from src.metrics import accuracy, total_cost
from src.routers.tfidf import TfidfRouter
from src.routers.threshold import select_threshold_for_target_accuracy

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / "data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl"
DEFAULT_THRESHOLD_GRID = tuple(step / 20 for step in range(21))
VALID_SPLITS = ("train", "val", "test")
ALLOWED_ROUTERS = ("R2_tfidf_binary", "R2_tfidf_multiclass")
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


def _row_cost(row: Mapping[str, Any], tier: str) -> float | None:
    key = f"cost_usd_{tier}" if f"cost_usd_{tier}" in row else f"cost_{tier}"
    return _parse_cost(row.get(key))


def _row_correct(row: Mapping[str, Any], tier: str) -> bool | None:
    val = row.get(f"correct_{tier}")
    if isinstance(val, (bool, np.bool_)):
        return bool(val)
    return None


def inspect_split_coverage(labels_path: Path, dataset_path: Path) -> dict[str, Any]:
    """Read dataset and labels JSONL files and return exact per-split coverage without leaking test."""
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
    for split in VALID_SPLITS:
        ds_ids = [rid for rid, row in dataset_by_id.items() if row.get("split") == split]
        assigned = 0
        unknown = 0
        missing_in_labels = 0
        inconsistent_assigned = 0
        label_counts = {"0": 0, "1": 0, "2": 0, "3": 0}
        for rid in ds_ids:
            rec = labels_by_id.get(rid)
            if rec is None:
                missing_in_labels += 1
                continue
            if rec.get("split") is not None and rec.get("split") != split:
                raise ValueError(f"Split mismatch for id={rid}: dataset={split} labels={rec.get('split')}")
            lbl = rec.get("label")
            status = rec.get("label_status")
            valid_booleans = all(_row_correct(rec, tier) is not None for tier in TIERS)
            if status == "assigned" and lbl in (0, 1, 2, 3) and not isinstance(lbl, bool):
                if valid_booleans:
                    assigned += 1
                    label_counts[str(int(lbl))] += 1
                else:
                    inconsistent_assigned += 1
                    unknown += 1
            else:
                unknown += 1
        splits[split] = {
            "total_dataset_rows": len(ds_ids),
            "assigned_rows": assigned,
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
        }

    val_ready = bool(splits["train"]["assigned_rows"] > 0 and splits["val"]["complete"] and not orphan_label_ids)
    test_ready = bool(val_ready and splits["test"]["complete"])
    return {
        "dataset_path": str(dataset_path),
        "dataset_sha256": sha256_file(dataset_path),
        "labels_path": str(labels_path),
        "labels_sha256": sha256_file(labels_path),
        "orphan_label_ids_count": len(orphan_label_ids),
        "splits": splits,
        "val_ready": val_ready,
        "test_ready": test_ready,
    }


def _load_assigned_split_df(labels_path: Path, dataset_path: Path, split: str) -> pd.DataFrame:
    if split not in VALID_SPLITS:
        raise ValueError(f"Invalid split: {split}")
    q_by_id = {str(r["id"]): r for r in _read_jsonl(dataset_path)}
    records: list[dict[str, Any]] = []
    for rec in _read_jsonl(labels_path):
        if rec.get("split") != split or rec.get("label_status") != "assigned":
            continue
        rid = str(rec["id"])
        ds_row = q_by_id.get(rid)
        if ds_row is None:
            raise ValueError(f"Label id={rid} missing from dataset")
        merged = dict(rec)
        merged["id"] = rid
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
    if any(v is None for v in correct_vals):
        acc = None
        ci_low, ci_high = None, None
    else:
        acc_list = [1.0 if v else 0.0 for v in correct_vals]
        acc = float(accuracy(correct_vals))
        ci_low, ci_high = bootstrap_ci(acc_list, stat_fn=np.mean, n_bootstrap=n_bootstrap, seed=seed)

    if any(c is None for c in cost_vals):
        tot_cost = None
        mean_cost = None
    else:
        tot_cost = float(total_cost(cost_vals))
        mean_cost = float(tot_cost / n) if n else None

    return {
        "system": name,
        "n_rows": n,
        "accuracy": acc,
        "accuracy_ci_low": ci_low,
        "accuracy_ci_high": ci_high,
        "total_cost_usd": tot_cost,
        "mean_cost_usd": mean_cost,
        "pct_local": 100.0 * tier_counts[0] / n if n else None,
        "pct_flash": 100.0 * tier_counts[1] / n if n else None,
        "pct_pro": 100.0 * tier_counts[2] / n if n else None,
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


def _sweep_router(df: pd.DataFrame, probs: np.ndarray, thresholds: Sequence[float]) -> pd.DataFrame:
    sweep_rows = []
    for tau in thresholds:
        res = _evaluate_choices(df, _choices_from_probs(probs, tau), name="sweep", n_bootstrap=10)
        sweep_rows.append({
            "threshold": float(tau),
            "accuracy": res["accuracy"],
            "cost_usd": res["total_cost_usd"],
        })
    return pd.DataFrame(sweep_rows)


def _baseline_rows_and_oracle(df: pd.DataFrame, *, seed: int, n_bootstrap: int) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    n = len(df)
    b0 = _evaluate_choices(df, [0] * n, name="B0_local", seed=seed, n_bootstrap=n_bootstrap)
    b1 = _evaluate_choices(df, [1] * n, name="B1_flash", seed=seed, n_bootstrap=n_bootstrap)
    b2 = _evaluate_choices(df, [2] * n, name="B2_pro", seed=seed, n_bootstrap=n_bootstrap)

    # Oracle B*: cheapest correct tier, fallback to local (0) when all wrong;
    # if any row lacks observed correctness on any tier, Oracle cannot be certified.
    oracle_choices: list[int] = []
    oracle_incomplete = False
    for row in df.to_dict(orient="records"):
        c_local = _row_correct(row, "local")
        c_flash = _row_correct(row, "flash")
        c_pro = _row_correct(row, "pro")
        if c_local is None or c_flash is None or c_pro is None:
            oracle_incomplete = True
            oracle_choices.append(0)
        elif c_local:
            oracle_choices.append(0)
        elif c_flash:
            oracle_choices.append(1)
        elif c_pro:
            oracle_choices.append(2)
        else:
            oracle_choices.append(0)
    b_star = _evaluate_choices(df, oracle_choices, name="B_star_oracle", seed=seed, n_bootstrap=n_bootstrap)
    if oracle_incomplete:
        b_star.update({
            "accuracy": None,
            "accuracy_ci_low": None,
            "accuracy_ci_high": None,
            "total_cost_usd": None,
            "mean_cost_usd": None,
            "pct_local": None,
            "pct_flash": None,
            "pct_pro": None,
        })

    baselines = {
        "B0_local": {"accuracy": b0["accuracy"], "cost_usd": b0["total_cost_usd"]},
        "B1_flash": {"accuracy": b1["accuracy"], "cost_usd": b1["total_cost_usd"]},
        "B2_pro": {"accuracy": b2["accuracy"], "cost_usd": b2["total_cost_usd"]},
    }
    return [b0, b1, b2, b_star], baselines


def _pareto_or_empty(sweep_df: pd.DataFrame, baselines: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    if (
        baselines["B0_local"]["cost_usd"] is None
        or baselines["B2_pro"]["cost_usd"] is None
        or sweep_df[["accuracy", "cost_usd"]].isna().any().any()
    ):
        return {"apgr": None, "cpt_50": None, "cpt_80": None}
    pareto = compute_pareto_metrics(sweep_df, baselines)
    return {"apgr": pareto.get("apgr"), "cpt_50": pareto.get("cpt_50"), "cpt_80": pareto.get("cpt_80")}


def _select_tau(sweep_df: pd.DataFrame, b2_accuracy: float | None, target_ratio: float = 0.95) -> float:
    if b2_accuracy is None or sweep_df[["accuracy", "cost_usd"]].isna().any().any():
        return 0.5
    selected = select_threshold_for_target_accuracy(
        sweep_df,
        target_accuracy=target_ratio * b2_accuracy - _FLOAT_TOL,
    )
    if selected is None or selected.get("threshold") is None:
        return 1.0
    return float(selected["threshold"])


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
) -> tuple[int, dict[str, Any]]:
    """Run fail-closed held-out evaluation and return (exit_code, report_dict)."""
    if mode not in ("check", "val", "test"):
        raise ValueError(f"Unsupported mode: {mode}")

    coverage = inspect_split_coverage(labels_path, dataset_path)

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

        summary_rows, baselines = _baseline_rows_and_oracle(val_df, seed=seed, n_bootstrap=n_bootstrap)
        for row in summary_rows:
            row.update({"selected_tau": None, "apgr": None, "cpt_50": None, "cpt_80": None})

        router_specs = [
            ("R2_tfidf_binary", TfidfRouter(mode="binary", random_state=seed)),
            ("R2_tfidf_multiclass", TfidfRouter(mode="multiclass", random_state=seed)),
        ]
        best_candidate: dict[str, Any] | None = None
        for router_name, router in router_specs:
            router.fit(train_df)
            probs = router.predict_proba(val_df["question"].tolist())
            sweep_df = _sweep_router(val_df, probs, DEFAULT_THRESHOLD_GRID)
            pareto = _pareto_or_empty(sweep_df, baselines)
            tau_star = _select_tau(sweep_df, baselines["B2_pro"]["accuracy"])
            metrics = _evaluate_choices(
                val_df, _choices_from_probs(probs, tau_star), name=router_name, seed=seed, n_bootstrap=n_bootstrap
            )
            metrics.update({"selected_tau": tau_star, **pareto})
            summary_rows.append(metrics)
            if best_candidate is None or (
                metrics["apgr"] is not None
                and (best_candidate["apgr"] is None or metrics["apgr"] > best_candidate["apgr"])
            ):
                best_candidate = metrics

        output_dir.mkdir(parents=True, exist_ok=True)
        val_csv = output_dir / "val_summary.csv"
        pd.DataFrame(summary_rows).to_csv(val_csv, index=False)

        assert best_candidate is not None
        val_lock = {
            "selected_router": best_candidate["system"],
            "selected_tau": best_candidate["selected_tau"],
            "seed": seed,
            "dataset_sha256": coverage["dataset_sha256"],
            "labels_sha256": coverage["labels_sha256"],
            "val_summary_csv": str(val_csv),
            "val_summary_sha256": sha256_file(val_csv),
        }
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

    train_df = _load_assigned_split_df(labels_path, dataset_path, "train")
    test_df = _load_assigned_split_df(labels_path, dataset_path, "test")
    _assert_disjoint_groups(train_df, test_df)

    summary_rows, baselines = _baseline_rows_and_oracle(test_df, seed=seed, n_bootstrap=n_bootstrap)
    for row in summary_rows:
        row.update({"selected_tau": None, "apgr": None, "cpt_50": None, "cpt_80": None})

    router_mode = "multiclass" if selected_name == "R2_tfidf_multiclass" else "binary"
    router = TfidfRouter(mode=router_mode, random_state=seed)
    router.fit(train_df)
    probs = router.predict_proba(test_df["question"].tolist())
    sweep_df = _sweep_router(test_df, probs, DEFAULT_THRESHOLD_GRID)
    pareto = _pareto_or_empty(sweep_df, baselines)
    test_metrics = _evaluate_choices(
        test_df, _choices_from_probs(probs, selected_tau), name=selected_name, seed=seed, n_bootstrap=n_bootstrap
    )
    test_metrics.update({"selected_tau": selected_tau, **pareto})
    summary_rows.append(test_metrics)

    output_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(summary_rows).to_csv(test_csv, index=False)
    manifest = {
        "mode": "test",
        "selected_router": selected_name,
        "selected_tau": selected_tau,
        "seed": seed,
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
