"""Offline TRAIN-CV diagnostic only; never loads held-out labels or model APIs.

Run: .venv/bin/python scripts/train_cv_data_size.py
Outputs stay in AP8001's authorized artifact directory. The coordinator can copy
them to the requested train-cv-ablation location after granting write ownership.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

# Bound numerical threads before importing numpy/sklearn; no network libraries.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "data/processed/audits/2026-12-23/kaggle-bundle-v2/train_labels_diagnostic.jsonl"
EMBED = ROOT / "data/processed/kaggle-outputs/2026-12-21/bge-m3"
OUTPUT = ROOT / "data/processed/autopilot/20261222-sol2/artifacts/AP8001"
FRACTIONS = (0.10, 0.25, 0.50, 1.0)
SEEDS = (42, 43, 44, 45, 46)


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_inputs():
    """Only this hardcoded train file plus embedding artifacts may be opened."""
    frame = pd.read_json(LABELS, lines=True, dtype={"id": str, "group_id": str})
    validate_labels(frame)
    ids_path = EMBED / "emb_bge-m3_ids.json"
    array_path = EMBED / "emb_bge-m3.npy"
    manifest_path = EMBED / "emb_manifest.json"
    paths = [LABELS, ids_path, array_path, manifest_path]
    hashes = {str(p.relative_to(ROOT)): sha256(p) for p in paths}
    manifest = json.loads(manifest_path.read_text())
    for path in (ids_path, array_path):
        if hashes[str(path.relative_to(ROOT))] != manifest["artifacts"][path.name]["sha256"]:
            raise ValueError(f"Embedding hash mismatch: {path.name}")
    ids = json.loads(ids_path.read_text())
    if not isinstance(ids, list) or any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError("Embedding IDs must be unique nonempty strings")
    positions = {key: i for i, key in enumerate(ids)}
    if not set(frame.id).issubset(positions):
        raise ValueError("Missing train embedding IDs")
    matrix = np.load(array_path, mmap_mode="r", allow_pickle=False)
    if matrix.ndim != 2 or matrix.shape[0] != len(ids):
        raise ValueError("Embedding shape mismatch")
    # Select train IDs immediately; other embeddings carry no labels and are unused.
    x = np.asarray(matrix[[positions[key] for key in frame.id]], dtype=np.float64)
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite train embeddings")
    return frame, x, hashes


def validate_labels(frame):
    if frame.empty or frame.columns.duplicated().any():
        raise ValueError("Empty or duplicate-column labels")
    for key in ("id", "group_id"):
        if key not in frame or not frame[key].map(lambda v: isinstance(v, str) and bool(v.strip())).all():
            raise ValueError(f"Invalid {key}")
    if frame.id.duplicated().any():
        raise ValueError("Duplicate train IDs")
    for tier in ("local", "flash", "pro"):
        key = f"correct_{tier}"
        if key not in frame or not frame[key].map(lambda v: isinstance(v, (bool, np.bool_))).all():
            raise ValueError(f"Missing/nonboolean {key}; missing is not incorrect")


def nested_subset(train_indices, fraction, seed):
    if not 0 < fraction <= 1:
        raise ValueError("Fraction must be in (0, 1]")
    return np.random.default_rng(seed).permutation(train_indices)[:max(1, int(len(train_indices) * fraction))]


def auc(y, scores):
    return float(roc_auc_score(y, scores)) if len(np.unique(y)) == 2 else None


def bootstrap_auc(y, predictions, groups, *, repeats=2000, seed=20261223):
    """Paired cluster bootstrap of mean seed-level OOF AUC, not independent fits.

    Conditional on fitted OOF models; overlapping fold training sets and model
    training uncertainty are NOT covered. Every seed/fraction shares each draw.
    """
    unique = np.unique(groups)
    members = [np.flatnonzero(groups == g) for g in unique]
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(repeats):
        idx = np.concatenate([members[i] for i in rng.integers(len(unique), size=len(unique))])
        if len(np.unique(y[idx])) < 2:
            continue
        draws.append([np.mean([auc(y[idx], scores[idx]) for scores in fraction]) for fraction in predictions])
    if not draws:
        raise ValueError("No two-class bootstrap draws")
    return np.asarray(draws)


def run_cv(frame, x, *, fractions=FRACTIONS, seeds=SEEDS, folds=5, bootstrap_repeats=2000):
    validate_labels(frame)
    if len(x) != len(frame) or np.ndim(x) != 2 or not np.isfinite(x).all():
        raise ValueError("Invalid aligned features")
    if frame.group_id.nunique() < folds or frame.correct_local.nunique() != 2:
        raise ValueError("Insufficient groups or target classes")
    y = frame.correct_local.to_numpy(dtype=int)
    groups = frame.group_id.to_numpy()
    splits = list(GroupKFold(n_splits=folds).split(x, y, groups))
    predictions = np.full((len(fractions), len(seeds), len(y)), np.nan)
    records = []
    for fi, fraction in enumerate(fractions):
        for si, seed in enumerate(seeds):
            for fold, (train, held) in enumerate(splits):
                selected = nested_subset(train, fraction, seed + fold * 1009)
                assert not set(groups[selected]) & set(groups[held])
                constant = len(np.unique(y[selected])) < 2
                if constant:
                    scores = np.full(len(held), float(y[selected][0]))
                else:
                    model = LogisticRegression(C=1.0, solver="lbfgs", max_iter=2000, random_state=seed)
                    model.fit(x[selected], y[selected])
                    if model.n_iter_.max() >= model.max_iter:
                        raise RuntimeError("Logistic regression did not converge")
                    scores = model.predict_proba(x[held])[:, 1]
                predictions[fi, si, held] = scores
                records.append(dict(fraction=fraction, seed=seed, fold=fold, n_fit=len(selected),
                                    fit_groups=len(set(groups[selected])), n_held=len(held),
                                    held_groups=len(set(groups[held])), auc=auc(y[held], scores),
                                    single_class_fit=constant,
                                    subset_sha256=hashlib.sha256("\n".join(frame.id.iloc[selected]).encode()).hexdigest()))
    assert np.isfinite(predictions).all()
    draws = bootstrap_auc(y, predictions, groups, repeats=bootstrap_repeats)
    table = []
    for fi, fraction in enumerate(fractions):
        subset = [r for r in records if r["fraction"] == fraction]
        seed_auc = [auc(y, scores) for scores in predictions[fi]]
        fold_means = [np.mean([r["auc"] for r in subset if r["fold"] == f and r["auc"] is not None])
                      for f in range(folds)]
        table.append(dict(fraction=fraction, n_fit_min=min(r["n_fit"] for r in subset),
                          n_fit_max=max(r["n_fit"] for r in subset), mean_oof_auc=float(np.mean(seed_auc)),
                          oof_auc_by_seed=seed_auc, seed_auc_sd=float(np.std(seed_auc, ddof=1)),
                          fold_mean_auc=fold_means, fold_mean_auc_sd=float(np.std(fold_means, ddof=1)),
                          auc_ci95=np.quantile(draws[:, fi], [.025, .975]).tolist(), apgr=None))
    # Last two fractions only; a CI containing zero is NOT evidence of a plateau.
    delta = draws[:, -1] - draws[:, -2]
    delta_ci = np.quantile(delta, [.025, .975]).tolist()
    plateau = bool(delta_ci[0] >= -0.01 and delta_ci[1] <= 0.01)
    return dict(scope="TRAIN-CV DIAGNOSTIC ONLY; not validation/test evaluation", n=len(frame),
                n_groups=int(frame.group_id.nunique()), target="correct_local", folds=folds,
                seeds=list(seeds), fractions=list(fractions), sampling="nested row subsets inside each fold training partition",
                model="BGE-M3 normalized embeddings; LogisticRegression C=1, lbfgs; no tuning/calibration",
                tier_counts={t: {"correct": int(frame[f"correct_{t}"].sum()),
                                  "incorrect": int((~frame[f"correct_{t}"]).sum())} for t in ("local", "flash", "pro")},
                uncertainty="95% percentile group bootstrap of mean seed OOF AUC, conditional on fits; not total training uncertainty. Fold SD descriptive, folds correlated.",
                bootstrap_repeats=bootstrap_repeats, bootstrap_valid=len(draws), bootstrap_seed=20261223,
                apgr=None, apgr_reason="Project APGR exists in eval.plots.compute_pareto_metrics but requires verified tier costs and routing scores; costs unavailable in allowed inputs; not fabricated.",
                results=table, fold_records=records,
                last_step=dict(auc_gain=table[-1]["mean_oof_auc"] - table[-2]["mean_oof_auc"],
                               paired_ci95=delta_ci, equivalence_margin_auc=.01, plateau_supported=plateau),
                conclusion_vi=("Chỉ có dấu hiệu phẳng có điều kiện ở bước cuối (biên ±0.01 AUC); chưa xác lập số nhãn đủ cho triển khai." if plateau else
                               "Chưa chứng minh đường cong phẳng ở biên ±0.01 AUC; chưa xác lập bao nhiêu nhãn là đủ. Không ngoại suy val/test."))


def write_outputs(result, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    output.mkdir(parents=True, exist_ok=True)
    (output / "data_size.json").write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    rows = result["results"]
    fig, ax = plt.subplots(figsize=(9, 5))
    sizes = [(r["n_fit_min"] + r["n_fit_max"]) / 2 for r in rows]
    means = [r["mean_oof_auc"] for r in rows]
    ax.plot(sizes, means, "o-", label="Mean seed OOF AUC")
    ax.fill_between(sizes, [r["auc_ci95"][0] for r in rows], [r["auc_ci95"][1] for r in rows], alpha=.2, label="95% conditional group bootstrap CI")
    ax.set(xlabel="Labels used per fold fit (not full dataset size)", ylabel="ROC AUC",
           title=f"TRAIN-CV diagnostic only — n={result['n']}, groups={result['n_groups']}; no val/test")
    ax.legend(); ax.grid(alpha=.25); fig.tight_layout()
    fig.savefig(output / "train_cv_data_size.png", dpi=160)
    plt.close(fig)
    lines = ["# TRAIN-CV diagnostic — AP8001 (KHÔNG phải val/test)", "", result["conclusion_vi"], "",
             f"n={result['n']}, groups={result['n_groups']}; GroupKFold={result['folds']}, seeds={result['seeds']}.",
             "", "|Train fraction|Labels/fit|OOF AUC|95% conditional CI|Fold SD|Seed SD|", "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"|{r['fraction']:.0%}|{r['n_fit_min']}–{r['n_fit_max']}|{r['mean_oof_auc']:.4f}|{r['auc_ci95'][0]:.4f}–{r['auc_ci95'][1]:.4f}|{r['fold_mean_auc_sd']:.4f}|{r['seed_auc_sd']:.4f}|")
    lines += ["", f"Last-step paired difference: {result['last_step']}", "", str(result["tier_counts"]),
              "Flash/Pro gần như toàn đúng: không đủ tín hiệu tin cậy cho mục tiêu tương ứng; chỉ train correct_local.",
              "", result["uncertainty"], result["apgr_reason"],
              "No hyperparameter selection; no calibrated probabilities or routing thresholds claimed. Nested subsets are by row, not by group; folds strictly group-disjoint.",
              "Pooled OOF AUC compares different fold models; fold means/SD also supplied. Seed replicates are not independent samples; 100% repeats identical data.",
              "Embedding file contains all IDs, but only train-ID rows are selected; no held-out labels/answers read. No API/network calls.",
              "Requested canonical output directory is outside writer allowlist; outputs retained here for coordinator integration.",
              "", "## Input SHA256", json.dumps(result["input_sha256"], indent=2),
              "", "## Reproduce", "`.venv/bin/python scripts/train_cv_data_size.py`", "Git: local only; existing unrelated modifications preserved."]
    (output / "TRAIN_CV_REPORT.md").write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap-repeats", type=int, default=2000)
    args = parser.parse_args()
    if args.bootstrap_repeats < 100:
        parser.error("At least 100 bootstrap repeats required")
    frame, x, hashes = load_inputs()
    result = run_cv(frame, x, bootstrap_repeats=args.bootstrap_repeats)
    result["input_sha256"] = hashes
    result["script_sha256"] = sha256(__file__)
    write_outputs(result, OUTPUT)
    print(json.dumps({"output": str(OUTPUT.relative_to(ROOT)), "n": result["n"], "n_groups": result["n_groups"], "last_step": result["last_step"]}))


if __name__ == "__main__":
    main()
