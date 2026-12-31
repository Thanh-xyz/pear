#!/usr/bin/env python
"""Train/val-only TF-IDF router tuning and metrics; never reads test data."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.metrics import apgr, cpt
from src.routers.tfidf import TIERS, TfidfRouter

BASE = ROOT / "data/processed/audits/2026-12-31/trainval-only"
DEFAULT_DATA = BASE / "dataset.jsonl"
DEFAULT_TRAIN = BASE / "train_labels.jsonl"
DEFAULT_VAL = BASE / "val_labels.jsonl"
DEFAULT_OUT = ROOT / "report/results/tfidf-router-val-20261231"
CS = (0.01, 0.1, 1.0, 10.0, 100.0)
WEIGHTS = (None, "balanced")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def load_join(dataset_path: Path, labels_path: Path, split: str) -> pd.DataFrame:
    labels = [json.loads(line) for line in labels_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not labels or len({str(x["id"]) for x in labels}) != len(labels):
        raise ValueError(f"empty or duplicate {split} label IDs")
    label_ids = {str(row["id"]) for row in labels}
    by_id = {}
    # Stream the file and only retain requested train/val IDs. Other split rows
    # (including any possible test rows) are not materialized or used.
    with dataset_path.open("r", encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            item = json.loads(line)
            rid = str(item.get("id"))
            if rid not in label_ids:
                continue
            if item.get("split") != split:
                raise ValueError(f"split mismatch while joining {split}")
            if rid in by_id:
                raise ValueError(f"duplicate {split} dataset ID {rid}")
            by_id[rid] = item
    rows = []
    for label in labels:
        rid = str(label["id"])
        item = by_id.get(rid)
        if item is None:
            raise ValueError(f"missing dataset row for {split} ID {rid}")
        for field in ("group_id", "source"):
            if str(label.get(field)) != str(item.get(field)):
                raise ValueError(f"{field} mismatch for {rid}")
        if not isinstance(label.get("question"), str) or label["question"] != item.get("question"):
            raise ValueError(f"question mismatch for {rid}")
        rows.append({"id": rid, "group_id": str(label["group_id"]), "source": str(label["source"]),
                     "question": item["question"], **{f"correct_{t}": label.get(f"correct_{t}") for t in TIERS}})
    frame = pd.DataFrame(rows)
    for tier in TIERS:
        vals = frame[f"correct_{tier}"].dropna()
        if not vals.map(lambda x: isinstance(x, bool)).all():
            raise ValueError(f"invalid correctness values for {split}/{tier}")
    return frame


def aucs(frame: pd.DataFrame, scores: np.ndarray) -> list[dict]:
    result = []
    for j, tier in enumerate(TIERS):
        known = frame[f"correct_{tier}"].notna().to_numpy()
        y = frame.loc[known, f"correct_{tier}"].astype(int).to_numpy()
        result.append({"tier": tier, "n": int(known.sum()), "positive": int(y.sum()),
                       "negative": int(len(y) - y.sum()),
                       "auc": float(roc_auc_score(y, scores[known, j])) if len(np.unique(y)) == 2 else None})
    return result


def dispatch(scores: np.ndarray, tau: float) -> np.ndarray:
    return np.array([next((int(i) for i, score in enumerate(row) if score >= tau), 2)
                     for row in scores], dtype=int)


def policy(frame: pd.DataFrame, selected: np.ndarray) -> dict:
    chosen = [frame.iloc[i][f"correct_{TIERS[t]}"] for i, t in enumerate(selected)]
    known = [x for x in chosen if pd.notna(x)]
    tier_share = float(np.mean(selected == 2))
    costs_present = False  # This trainval-only bundle has no verified per-tier cost source.
    return {"n": len(selected), "correct_observed": len(known), "correct_missing": len(selected) - len(known),
            "accuracy": float(np.mean(known)) if known else None, "pro_tier_share": tier_share,
            "cost_usd": None if not costs_present else None, "cost_missing": len(selected)}


def evaluate(frame: pd.DataFrame, scores: np.ndarray) -> tuple[list[dict], dict]:
    points = []
    for tau in np.linspace(0, 1, 101):
        selected = dispatch(scores, float(tau))
        row = {"tau": float(tau), **policy(frame, selected)}
        points.append(row)
    # APGR/CPT are defined over a full weak-to-strong curve; endpoints are baselines,
    # not fabricated observed router policies. Accuracy uses only known selected labels.
    known_all = frame[list(f"correct_{t}" for t in TIERS)].notna().all(axis=1).to_numpy()
    complete = frame.loc[known_all].reset_index(drop=True)
    complete_scores = scores[known_all]
    metrics = {"complete_tier_rows": int(len(complete)), "val_rows": int(len(frame)),
               "auc_by_tier": aucs(frame, scores)}
    if len(complete):
        acc0 = float(complete.correct_local.mean())
        acc2 = float(complete.correct_pro.mean())
        curve = [{"strong_call_share": 0.0, "accuracy": acc0}]
        for tau in np.linspace(0, 1, 101):
            sel = dispatch(complete_scores, float(tau))
            curve.append({"strong_call_share": float(np.mean(sel == 2)),
                          "accuracy": float(np.mean([complete.iloc[i][f"correct_{TIERS[t]}"]
                                                       for i, t in enumerate(sel)]))})
        curve.append({"strong_call_share": 1.0, "accuracy": acc2})
        # Resolve duplicate shares by keeping best accuracy at each observed share.
        curve_frame = pd.DataFrame(curve).groupby("strong_call_share", as_index=False).accuracy.max()
        curve_frame = pd.concat([pd.DataFrame([{"strong_call_share": 0.0, "accuracy": acc0}]),
                                 curve_frame[curve_frame.strong_call_share > 0],
                                 pd.DataFrame([{"strong_call_share": 1.0, "accuracy": acc2}])], ignore_index=True)
        curve_frame = curve_frame.groupby("strong_call_share", as_index=False).accuracy.max().sort_values("strong_call_share")
        metrics.update({"local_baseline_accuracy": acc0, "pro_baseline_accuracy": acc2,
                        "apgr": apgr(curve_frame, acc0, acc2),
                        "cpt50": cpt(curve_frame, 0.5, acc0, acc2),
                        "cpt80": cpt(curve_frame, 0.8, acc0, acc2)})
    else:
        metrics.update({"local_baseline_accuracy": None, "pro_baseline_accuracy": None,
                        "apgr": None, "cpt50": None, "cpt80": None})
    # Monetary target is explicitly null because the permitted inputs contain no cost columns.
    metrics["accuracy_at_cost_30pct_b2"] = None
    metrics["cost_source"] = None
    return points, metrics


def run(dataset_path: Path = DEFAULT_DATA, train_path: Path = DEFAULT_TRAIN,
        val_path: Path = DEFAULT_VAL, out_dir: Path = DEFAULT_OUT) -> dict:
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"refusing to overwrite non-empty output: {out_dir}")
    train, val = load_join(dataset_path, train_path, "train"), load_join(dataset_path, val_path, "val")
    if train.empty or val.empty or len(train) != 724 or len(val) != 480:
        raise ValueError(f"unexpected bundle scope: train={len(train)}, val={len(val)}")
    fit = train[["question", *(f"correct_{t}" for t in TIERS)]]
    candidates = []
    for c_value in CS:
        for weight in WEIGHTS:
            model = TfidfRouter(C=c_value, class_weight=weight, random_state=42).fit(fit)
            scores = model.predict_proba(val.question.tolist())
            by_tier = aucs(val, scores)
            finite = [x["auc"] for x in by_tier if x["auc"] is not None]
            candidates.append({"C": c_value, "class_weight": weight, "mean_tier_auc": float(np.mean(finite)) if finite else None,
                               "auc_by_tier": by_tier, "scores": scores})
    # Deterministic selection: highest mean available tier AUC; ties favor unweighted then lower C.
    ranked = sorted(candidates, key=lambda x: (-(x["mean_tier_auc"] if x["mean_tier_auc"] is not None else -1),
                                                x["class_weight"] is not None, x["C"]))
    best = ranked[0]
    points, metrics = evaluate(val, best["scores"])
    out_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{k: v for k, v in x.items() if k != "scores"} for x in candidates]).to_json(
        out_dir / "tuning.json", orient="records", force_ascii=False, indent=2)
    pd.DataFrame(points).to_csv(out_dir / "cost_accuracy_curve.csv", index=False)
    (out_dir / "metrics.json").write_text(json.dumps({"selected": {k: best[k] for k in ("C", "class_weight", "mean_tier_auc")},
        **metrics, "policy_scope": "val; selected-tier missing correctness excluded from accuracy denominator",
        "cost_30pct_b2_note": "null: no per-tier costs in allowed inputs"}, ensure_ascii=False, indent=2) + "\n")
    fig, ax = plt.subplots(figsize=(7, 5))
    curve = pd.DataFrame(points).dropna(subset=["accuracy"])
    ax.plot(curve.pro_tier_share, curve.accuracy, marker=".", markersize=2, linewidth=1)
    ax.set(xlabel="Pro-tier call share (cost proxy; monetary cost unavailable)", ylabel="Accuracy on observed selected labels",
           title="TF-IDF router val: accuracy vs Pro-tier share")
    ax.grid(True, alpha=.25); fig.tight_layout(); fig.savefig(out_dir / "cost_accuracy_curve.png", dpi=160); plt.close(fig)
    inputs = {str(p.relative_to(ROOT)): sha256(p) for p in (dataset_path, train_path, val_path)}
    outputs = {name: sha256(out_dir / name) for name in ("tuning.json", "metrics.json", "cost_accuracy_curve.csv", "cost_accuracy_curve.png")}
    manifest = {"task_id": "AP15002b", "scope": "train/val only; no test split opened or used",
                "train_rows": len(train), "val_rows": len(val), "train_labels_scope": "724 diagnostic labels from Kaggle bundle v3",
                "inputs": inputs, "outputs": outputs, "model": "TfidfRouter word 1-2 + char_wb 2-5; LogisticRegression",
                "tuning": {"C": list(CS), "class_weight": [None, "balanced"], "selection": "mean available val tier AUC"},
                "cost_usd": None, "accuracy_at_cost_30pct_b2": None}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return {"train_rows": len(train), "val_rows": len(val), "selected": manifest["tuning"], "metrics": metrics,
            "input_hashes": inputs, "output_hashes": outputs}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--train-labels", type=Path, default=DEFAULT_TRAIN)
    parser.add_argument("--val-labels", type=Path, default=DEFAULT_VAL)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    print(json.dumps(run(args.dataset, args.train_labels, args.val_labels, args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
