"""Synthetic-only validation selection followed by locked holdout replay."""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from eval.ablation import run_price_sensitivity_ablation, run_tier_count_ablation
from src.routers.base import Router

TIERS = ("local", "flash", "pro")
GRID = (0.0, 0.5, 0.7, 1.0)
MULTIPLIERS = (1.0, 0.5)
POLICY = "first_local_then_flash_ge_tau_else_pro_v1"


def digest(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()).hexdigest()


def records(frame):
    return json.loads(frame.to_json(orient="records", double_precision=15))


def build_fixture():
    """Hand-authored, independent scores; monetary units are synthetic USD."""
    def frame(split):
        result = pd.DataFrame({
            "id": [f"synthetic-{split}-{i}" for i in range(4)],
            "group_id": [f"{split}-group-{i}" for i in range(4)],
            "split": [split] * 4, "source": ["synthetic"] * 4,
            "correct_local": [True, True, False, False],
            "correct_flash": [True] * 4, "correct_pro": [True] * 4,
            "cost_local": [0.0] * 4, "cost_flash": [3.0] * 4,
            "cost_pro": [4.0] * 4,
            "score_local": [0.8, 0.8, 0.1, 0.1],
            "score_flash": [0.6] * 4, "score_pro": [0.9] * 4,
        }).astype(object)
        if split == "holdout":
            result["correct_local"] = [True, False, False, False]
            result["correct_flash"] = [True, True, False, True]
            result["correct_pro"] = [True, True, True, False]
        return result
    return frame("val"), frame("holdout")


def _validate(frame, split):
    if frame.empty or not frame["split"].eq(split).all():
        raise ValueError(f"expected nonempty synthetic {split}")
    if not frame["source"].eq("synthetic").all():
        raise ValueError("only synthetic rows allowed")
    for column in ("id", "group_id"):
        if not all(isinstance(v, str) and v.strip() for v in frame[column]):
            raise ValueError(f"invalid {column}")
    if frame["id"].duplicated().any():
        raise ValueError("duplicate id")
    return frame.sort_values("id").reset_index(drop=True)


def _scores(frame):
    return frame[[f"score_{tier}" for tier in TIERS]].to_numpy(dtype=float)


class _ReplayRouter(Router):
    def __init__(self, scores):
        self.scores = scores

    def predict_proba(self, questions):
        return self.scores


def select_on_val(val, *, thresholds=GRID, multipliers=MULTIPLIERS, target_ratio=0.95):
    """No holdout argument: only validation can influence this lock."""
    val = _validate(val, "val")
    config = {"grid": list(thresholds), "multipliers": list(multipliers),
              "target_ratio": target_ratio, "policy": POLICY,
              "cost_semantics": "synthetic_USD_selected_tier_not_provider_price"}
    selected = records(run_price_sensitivity_ablation(
        val, _scores(val), thresholds=thresholds,
        pro_price_multipliers=multipliers, target_accuracy_ratio=target_ratio))
    for row in selected:
        row["status"] = "selected" if row["optimal_tau"] is not None else "unselected"
    lock = {"kind": "synthetic_only_not_production_val_lock", "selection_split": "val",
            "config": config, "config_sha256": digest(config),
            "val_fixture": records(val), "val_fixture_sha256": digest(records(val)),
            "selections": selected}
    return {**lock, "lock_sha256": digest(lock)}


def replay_locked(lock, holdout):
    """Replay exactly one locked tau per multiplier; never search on holdout."""
    body = {k: v for k, v in lock.items() if k != "lock_sha256"}
    if digest(body) != lock["lock_sha256"]:
        raise ValueError("lock hash mismatch")
    if (digest(lock["config"]) != lock["config_sha256"]
            or digest(lock["val_fixture"]) != lock["val_fixture_sha256"]
            or lock["config"]["policy"] != POLICY):
        raise ValueError("lock config/fixture mismatch")
    holdout = _validate(holdout, "holdout")
    for column in ("id", "group_id"):
        if set(holdout[column]) & {row[column] for row in lock["val_fixture"]}:
            raise ValueError(f"val/holdout {column} overlap")
    replay = []
    for chosen in lock["selections"]:
        tau = chosen["optimal_tau"]
        entry = {"pro_price_multiplier": chosen["pro_price_multiplier"],
                 "locked_tau": tau, "status": "unselected",
                 "accuracy": None, "total_cost_usd": None, "routes": []}
        if tau is not None:
            scaled = holdout.copy()
            # Preserve missing/unknown costs rather than treating them as free.
            scaled["cost_pro"] = pd.to_numeric(scaled["cost_pro"], errors="coerce")
            scaled["cost_pro"] *= chosen["pro_price_multiplier"]
            metrics = records(run_tier_count_ablation(
                scaled, _scores(scaled), thresholds=(tau,))["three_tier"])[0]
            choices = _ReplayRouter(_scores(scaled)).route(scaled["id"].tolist(), tau)
            entry.update(accuracy=metrics["accuracy"], total_cost_usd=metrics["total_cost_usd"],
                         status="replayed" if metrics["total_cost_usd"] is not None else "cost_unknown",
                         routes=[{"id": row.id, "group_id": row.group_id, "tier": TIERS[tier]}
                                 for row, tier in zip(scaled.itertuples(), choices)])
        replay.append(entry)
    return {"lock_sha256": lock["lock_sha256"], "replay_split": "holdout",
            "holdout_fixture": records(holdout),
            "holdout_fixture_sha256": digest(records(holdout)), "results": replay}


def run_example():
    val, holdout = build_fixture()
    lock = select_on_val(val)
    return {"scope": "offline_week07_question29_only_not_test_once_or_production",
            "lock": lock, "replay": replay_locked(lock, holdout)}


if __name__ == "__main__":
    print(json.dumps(run_example(), ensure_ascii=False, indent=2, allow_nan=False))
