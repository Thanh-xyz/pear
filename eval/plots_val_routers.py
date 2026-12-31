#!/usr/bin/env python
"""Build a val-only router metric/threshold audit without inventing costs.

Cost is deliberately null: authenticated token presence is not inspected and no
verified per-request tier cost is part of these val prediction artifacts.
"""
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

OUT = ROOT / "report/results/router-plots-val-20261231"
TFIDF_CURVE = ROOT / "report/results/tfidf-router-val-20261231/cost_accuracy_curve.csv"
TFIDF_METRICS = ROOT / "report/results/tfidf-router-val-20261231/metrics.json"
TFIDF_MANIFEST = ROOT / "report/results/tfidf-router-val-20261231/manifest.json"
PHOBERT_PRED = ROOT / "models/phobert_router/val_predictions_phobert.jsonl"
XLMR_PRED = ROOT / "models/xlmr_router/val_predictions_xlmr.jsonl"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _router_predictions(path: Path, router_name: str) -> tuple[pd.DataFrame, dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    frame = pd.DataFrame(rows)
    required = {"id", "p_local", "p_flash", "p_pro", "correct_local", "correct_flash", "correct_pro"}
    if frame.empty or not required.issubset(frame) or frame.id.map(lambda x: not isinstance(x, str)).any():
        raise ValueError(f"{router_name} val predictions have invalid schema/IDs")
    if frame.id.duplicated().any():
        raise ValueError(f"duplicate {router_name} val IDs")
    tiers = ("local", "flash", "pro")
    scores = frame[["p_" + t for t in tiers]].to_numpy(float)
    if not np.isfinite(scores).all() or ((scores < 0) | (scores > 1)).any():
        raise ValueError(f"invalid {router_name} scores")
    aucs = {}
    for tier in tiers:
        good = frame["correct_" + tier].notna()
        labels = frame.loc[good, "correct_" + tier]
        if not labels.map(lambda v: isinstance(v, (bool, np.bool_))).all():
            raise ValueError("correctness must be boolean or missing")
        aucs[tier] = (float(roc_auc_score(labels.astype(int), frame.loc[good, "p_" + tier]))
                      if labels.nunique() == 2 else None)
    local_known = frame.correct_local.notna()
    local_baseline = float(frame.loc[local_known, "correct_local"].astype(bool).mean()) if local_known.any() else None
    complete = frame.dropna(subset=["correct_" + t for t in tiers]).copy()
    complete_local_baseline = float(complete.correct_local.astype(bool).mean()) if len(complete) else None
    oracle = float(np.maximum.reduce([complete["correct_" + t].astype(bool).to_numpy() for t in tiers]).mean()) if len(complete) else None
    complete_curve = []
    if len(complete):
        complete_scores = complete[["p_" + t for t in tiers]].to_numpy(float)
        complete_curve.append({"strong_call_share": 0.0, "accuracy": complete_local_baseline})
        for tau in np.linspace(0, 1, 101):
            passed = complete_scores >= tau
            selected = np.argmax(passed, axis=1)
            selected[~passed.any(axis=1)] = 2
            acc = np.mean([bool(complete.iloc[i]["correct_" + tiers[j]]) for i, j in enumerate(selected)])
            complete_curve.append({"strong_call_share": float(np.mean(selected == 2)), "accuracy": float(acc)})
        complete_curve.append({"strong_call_share": 1.0, "accuracy": oracle})
        curve_frame = pd.DataFrame(complete_curve).groupby("strong_call_share", as_index=False).accuracy.max()
        curve_frame = pd.concat([pd.DataFrame([{"strong_call_share": 0.0, "accuracy": complete_local_baseline}]),
                                 curve_frame[curve_frame.strong_call_share.gt(0) & curve_frame.strong_call_share.lt(1)],
                                 pd.DataFrame([{"strong_call_share": 1.0, "accuracy": oracle}])], ignore_index=True)
        apgr_value = apgr(curve_frame, complete_local_baseline, oracle)
        cpt50_value = cpt(curve_frame, 0.5, complete_local_baseline, oracle)
        cpt80_value = cpt(curve_frame, 0.8, complete_local_baseline, oracle)
    else:
        apgr_value = cpt50_value = cpt80_value = None
    curve = []
    for tau in np.linspace(0, 1, 101):
        selected = np.argmax(scores >= tau, axis=1)  # fallback to pro when no score clears tau
        no_hit = ~(scores >= tau).any(axis=1)
        selected[no_hit] = 2
        vals = [frame.iloc[i]["correct_" + tiers[j]] for i, j in enumerate(selected)]
        known = [v for v in vals if pd.notna(v)]
        curve.append({"router": router_name, "tau": float(tau), "n_total": len(frame),
                      "correct_observed": len(known), "correct_missing": len(vals)-len(known),
                      "accuracy": float(np.mean(known)) if known else None,
                      "pro_tier_share": float(np.mean(selected == 2)),
                      "accuracy_denominator": len(known),
                      "cost_usd": None, "cost_missing": len(frame), "cost_status": "unknown_no_verified_per_request_cost"})
    metrics = {"router": router_name, "n": len(frame), "auc_local": aucs["local"],
               "auc_flash": aucs["flash"], "auc_pro": aucs["pro"], "apgr": apgr_value,
               "cpt50": cpt50_value, "cpt80": cpt80_value,
               "baseline_local_accuracy_local_observed": local_baseline,
               "baseline_local_n": int(local_known.sum()),
               "baseline_local_accuracy_complete_tier": complete_local_baseline,
               "oracle_accuracy_complete": oracle, "complete_tier_rows": len(complete),
               "always_local_accuracy": local_baseline,
               "always_local_n": int(local_known.sum()),
               "always_pro_accuracy": (float(frame.loc[frame.correct_pro.notna(), "correct_pro"].astype(bool).mean()) if frame.correct_pro.notna().any() else None),
               "always_pro_n": int(frame.correct_pro.notna().sum()),
               # Uniform random tier per row: average the three binary outcomes
               # within each fully observed row, then average across that cohort.
               "random_expected_accuracy_complete_tier": (float(complete[["correct_" + t for t in tiers]].astype(bool).mean(axis=1).mean()) if len(complete) else None),
               "random_expected_n": int(len(complete)),
               "note": "τ accuracy uses observed selected correctness with n_total/observed/missing per point; APGR/CPT endpoints and random expectation use fixed complete-tier cohort only"}
    return pd.DataFrame(curve), metrics


def _phobert(path: Path) -> tuple[pd.DataFrame, dict]:
    """Compatibility name retained for existing tests/callers."""
    return _router_predictions(path, "PhoBERT")


def _baselines(router: str, metrics: dict) -> list[dict]:
    specs = (("Always local", "always_local_accuracy", "always_local_n", "local-observed"),
             ("Always pro", "always_pro_accuracy", "always_pro_n", "pro-observed"),
             ("Random (expected)", "random_expected_accuracy_complete_tier", "random_expected_n", "complete-tier"))
    rows = []
    for label, value_key, count_key, cohort in specs:
        value, cohort_n = metrics.get(value_key), metrics.get(count_key)
        n_total = metrics.get("n")
        rows.append({"router": label, "source_router": router, "tau": None,
                     "baseline_constant": True, "baseline_cohort": cohort,
                     "n_total": n_total, "cohort_n": cohort_n,
                     "correct_observed": cohort_n if value is not None else None,
                     "correct_missing": None, "rows_outside_cohort": (n_total - cohort_n) if n_total is not None and cohort_n is not None else None,
                     "accuracy": value, "accuracy_denominator": cohort_n,
                     "pro_tier_share": (1.0 if label == "Always pro" else 0.0 if label == "Always local" else None),
                     "cost_usd": None, "cost_missing": n_total,
                     "cost_status": "unknown_no_verified_per_request_cost"})
    return rows


def build(out_dir: Path = OUT) -> dict:
    for path in (TFIDF_CURVE, TFIDF_METRICS, TFIDF_MANIFEST, PHOBERT_PRED, XLMR_PRED):
        if not path.is_file():
            raise FileNotFoundError(path)
    tfmanifest = json.loads(TFIDF_MANIFEST.read_text(encoding="utf-8"))
    expected_curve_hash = tfmanifest.get("outputs", {}).get("cost_accuracy_curve.csv")
    actual_curve_hash = sha256(TFIDF_CURVE)
    if not expected_curve_hash or expected_curve_hash != actual_curve_hash:
        raise ValueError("TF-IDF val curve SHA-256 does not match 2026-12-31 manifest")
    tfcurve = pd.read_csv(TFIDF_CURVE)
    tfmetrics = json.loads(TFIDF_METRICS.read_text(encoding="utf-8"))
    if not {"tau", "n", "accuracy", "cost_usd", "cost_missing"}.issubset(tfcurve.columns):
        raise ValueError("TF-IDF curve schema mismatch")
    if not {"correct_observed", "correct_missing"}.issubset(tfcurve.columns):
        raise ValueError("TF-IDF curve must expose observed and missing correctness counts")
    tfcurve["n_total"] = tfcurve["n"]
    tfcurve["accuracy_denominator"] = tfcurve["correct_observed"]
    tfcurve["router"] = "TF-IDF"
    tfcurve["cost_usd"] = None
    tfcurve["cost_status"] = "unknown_no_verified_per_request_cost"
    phocurve, phometrics = _phobert(PHOBERT_PRED)
    xlcurve, xlmetrics = _router_predictions(XLMR_PRED, "XLM-R")
    curves = pd.concat([tfcurve, phocurve, xlcurve], ignore_index=True, sort=False)
    tf_local = next((x for x in tfmetrics.get("auc_by_tier", []) if x["tier"] == "local"), {})
    metrics = [{"router": "TF-IDF", "n": tfmetrics.get("val_rows"),
                "auc_local": tf_local.get("auc"),
                "auc_flash": next((x["auc"] for x in tfmetrics.get("auc_by_tier", []) if x["tier"] == "flash"), None),
                "auc_pro": next((x["auc"] for x in tfmetrics.get("auc_by_tier", []) if x["tier"] == "pro"), None),
                "apgr": tfmetrics.get("apgr"), "cpt50": tfmetrics.get("cpt50"), "cpt80": tfmetrics.get("cpt80"),
                "baseline_local_accuracy_local_observed": (tf_local.get("positive") / tf_local.get("n") if tf_local.get("n") else None),
                "baseline_local_n": tf_local.get("n"),
                "baseline_local_accuracy_complete_tier": tfmetrics.get("local_baseline_accuracy"),
                "oracle_accuracy_complete": None, "complete_tier_rows": tfmetrics.get("complete_tier_rows"),
                "always_local_accuracy": (tf_local.get("positive") / tf_local.get("n") if tf_local.get("n") else None),
                "always_local_n": tf_local.get("n"), "always_pro_accuracy": None, "always_pro_n": None,
                "random_expected_accuracy_complete_tier": None, "random_expected_n": tfmetrics.get("complete_tier_rows"),
                "note": "TF-IDF always-pro/random expectation unavailable from supplied aggregate-only correctness; cost null"}, phometrics, xlmetrics]
    # Add explicitly labeled expected/fixed baselines for each prediction-backed router.
    baseline_curves = pd.DataFrame(_baselines("PhoBERT", phometrics) + _baselines("XLM-R", xlmetrics))
    baseline_only_cols = ["baseline_constant", "baseline_cohort", "cohort_n", "rows_outside_cohort"]
    for column in baseline_only_cols:
        if column not in curves:
            curves[column] = None
    curves = pd.DataFrame(curves.to_dict(orient="records") + baseline_curves.to_dict(orient="records"))
    for source_router, source_metrics in (("PhoBERT", phometrics), ("XLM-R", xlmetrics)):
        for label, key, nkey in (("Always local", "always_local_accuracy", "always_local_n"),
                                 ("Always pro", "always_pro_accuracy", "always_pro_n"),
                                 ("Random (expected)", "random_expected_accuracy_complete_tier", "random_expected_n")):
            metrics.append({"router": label, "source_router": source_router,
                            "n": source_metrics.get(nkey), "accuracy": source_metrics.get(key),
                            "note": "Observed denominator for fixed tier; random is expectation on complete-tier cohort"})
    metrics_df = pd.DataFrame(metrics)
    out_dir.mkdir(parents=True, exist_ok=True)
    curves.to_csv(out_dir / "threshold_metrics.csv", index=False)
    metrics_df.to_csv(out_dir / "router_metrics.csv", index=False)
    fig, ax = plt.subplots(figsize=(9, 5.2))
    for router, group in curves.groupby("router", sort=False):
        if router in {"Always local", "Always pro", "Random (expected)"}:
            for _, row in group.iterrows():
                ax.axhline(row.accuracy, label=f"{router} — {row.source_router} (n={row.cohort_n}/{row.n_total})", linewidth=1.2, linestyle="--")
        else:
            ax.plot(group.tau, group.accuracy, label=f"{router} accuracy", linewidth=1.8)
    ax.set(xlabel="τ", ylabel="Accuracy among observed selected labels", title="Validation router accuracy by threshold (denominators vary)")
    ax.grid(alpha=.25)
    ax.legend()
    fig.text(.5, .01, "Cost–Accuracy coordinates not drawn: no verified per-request cost source; cost = null.", ha="center", fontsize=9)
    fig.tight_layout(rect=(0, .04, 1, 1))
    fig.savefig(out_dir / "accuracy_by_tau.png", dpi=160)
    plt.close(fig)
    inputs = {str(p.relative_to(ROOT)): sha256(p) for p in (TFIDF_CURVE, TFIDF_METRICS, TFIDF_MANIFEST, PHOBERT_PRED, XLMR_PRED)}
    manifest = {"task_id": "AP17001", "split": "val only", "inputs": inputs,
                "outputs": {p.name: sha256(p) for p in out_dir.iterdir()
                            if p.is_file() and p.name != "manifest.json"},
                "curve_rows": len(curves), "router_metric_rows": len(metrics_df), "cost_usd": None,
                "cost_reason": "No authenticated-token status inspected; no verified per-request router/tier costs supplied.",
                "scope_note": "Threshold curves include TF-IDF, PhoBERT, XLM-R plus fixed/expected baselines. Summary-only routers without compatible per-ID threshold predictions are excluded.",
                "baseline_semantics": "Baseline rows have tau=null and occur once per source router/policy. n_total is full val rows; cohort_n/accuracy_denominator is actual policy-specific denominator; correct_missing=null because rows outside cohort are not asserted to be errors; rows_outside_cohort is explicit. Random (expected) uses uniform tier selection independently per row, averaged over complete-tier rows.",
                "summary_only_routers_excluded": ["R1_rule", "R1_tree", "R2_tfidf_binary", "R2_tfidf_multiclass", "R3_embed", "R4_PhoBERT", "R5", "R6", "R7"],
                "oracle_note": "No cross-router nearest-oracle ranking asserted: router-specific per-tier observed labels and complete-tier cohorts must be aligned and equivalence of underlying labels independently verified first."
                , "oracle_note_by_router": {"PhoBERT": {"complete_tier_rows": phometrics["complete_tier_rows"], "oracle_accuracy": phometrics["oracle_accuracy_complete"]}, "XLM-R": {"complete_tier_rows": xlmetrics["complete_tier_rows"], "oracle_accuracy": xlmetrics["oracle_accuracy_complete"]}}}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    print(json.dumps(build(args.out), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
