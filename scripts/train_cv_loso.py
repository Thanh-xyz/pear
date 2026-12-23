"""Offline train-only GroupKFold/leave-one-source-out diagnostic (not val/test).

Only the pinned train label file and BGE-M3 directory are read as data.
Run: .venv/bin/python scripts/train_cv_loso.py
Outputs stay in the AP8003 artifact ownership; coordinator may publish a copy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / "data/processed/audits/2026-12-23/kaggle-bundle-v2/train_labels_diagnostic.jsonl"
EMBEDDINGS = ROOT / "data/processed/kaggle-outputs/2026-12-21/bge-m3"
OUTPUT = ROOT / "data/processed/autopilot/20261222-sol2/artifacts/AP8003"
SOURCES = ("math_vi", "vigsm8k", "vimathqa", "vnhsge")
SEED = 42


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def align_inputs(rows, ids, embeddings):
    """Join by ID, never by position; no correctness columns become features."""
    frame = pd.DataFrame(rows)
    required = {"id", "source", "group_id", "correct_local"}
    if not required.issubset(frame.columns) or frame.empty:
        raise ValueError("Missing train diagnostic fields")
    if frame[list(required)].isna().any().any():
        raise ValueError("Missing ID/group/source/target")
    if any(not isinstance(v, str) or not v for c in ("id", "group_id", "source") for v in frame[c]):
        raise ValueError("IDs, groups, sources must be nonempty strings")
    if frame.id.duplicated().any() or len(ids) != len(set(ids)):
        raise ValueError("Duplicate IDs")
    if set(frame.source) != set(SOURCES):
        raise ValueError("Expected all four pinned sources")
    if any(type(v) is not bool for v in frame.correct_local):
        raise ValueError("correct_local must contain explicit booleans")
    if embeddings.ndim != 2 or len(ids) != len(embeddings):
        raise ValueError("Embedding dimensions/IDs disagree")
    lookup = {v: i for i, v in enumerate(ids)}
    if not set(frame.id).issubset(lookup):
        raise ValueError("Train IDs missing embeddings")
    x = np.asarray(embeddings[[lookup[v] for v in frame.id]], dtype=np.float64)
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite train embeddings")
    return frame, x


def load_inputs():
    paths = [LABELS, EMBEDDINGS / "emb_bge-m3_ids.json",
             EMBEDDINGS / "emb_bge-m3.npy", EMBEDDINGS / "emb_manifest.json"]
    hashes = {str(p.relative_to(ROOT)): sha256(p) for p in paths}
    manifest = json.loads(paths[3].read_text())
    for p in paths[1:3]:
        if hashes[str(p.relative_to(ROOT))] != manifest["artifacts"][p.name]["sha256"]:
            raise ValueError("Embedding manifest hash mismatch")
    rows = [json.loads(line) for line in LABELS.read_text().splitlines() if line.strip()]
    frame, x = align_inputs(rows, json.loads(paths[1].read_text()),
                            np.load(paths[2], allow_pickle=False, mmap_mode="r"))
    return frame, x, hashes


def auc(y, scores):
    return float(roc_auc_score(y, scores)) if len(np.unique(y)) == 2 else None


def fit_predict(x, y, train, test):
    if not len(train):
        raise ValueError("Empty training fold")
    if len(np.unique(y[train])) != 2:
        raise ValueError("Training fold has only one class; diagnostic unavailable")
    model = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, solver="liblinear", random_state=SEED, max_iter=2000))
    model.fit(x[train], y[train])
    return model.predict_proba(x[test])[:, 1]


def group_folds(groups, n_splits=5):
    # Seeded permutation of unique group identifiers before deterministic GroupKFold.
    unique = np.unique(groups)
    if len(unique) < n_splits:
        raise ValueError("Insufficient groups for GroupKFold")
    mapping = dict(zip(unique, np.random.default_rng(SEED).permutation(len(unique))))
    encoded = np.array([mapping[g] for g in groups])
    return list(GroupKFold(n_splits=n_splits).split(encoded, groups=encoded))


def interval(y, scores, groups, other=None, repeats=1000):
    """Percentile group bootstrap; conditional on fitted OOF scores, not refits."""
    rng = np.random.default_rng(SEED)
    unique = np.unique(groups)
    members = {g: np.flatnonzero(groups == g) for g in unique}
    values = []
    for _ in range(repeats):
        idx = np.concatenate([members[g] for g in rng.choice(unique, len(unique), replace=True)])
        value = auc(y[idx], scores[idx])
        if value is not None:
            values.append(value if other is None else value - auc(y[idx], other[idx]))
    return {"ci95": np.quantile(values, [.025, .975]).tolist() if values else None,
            "valid_bootstraps": len(values), "requested_bootstraps": repeats}


def evaluate(frame, x, repeats=1000):
    y = frame.correct_local.to_numpy(dtype=int)
    groups = frame.group_id.to_numpy()
    source = frame.source.to_numpy()
    regular = np.full(len(y), np.nan)
    folds = []
    for number, (train, test) in enumerate(group_folds(groups)):
        assert not set(groups[train]) & set(groups[test])
        regular[test] = fit_predict(x, y, train, test)
        folds.append({"fold": number, "n_train": len(train), "n_eval": len(test),
                      "groups_train": len(set(groups[train])), "groups_eval": len(set(groups[test])),
                      "auc": auc(y[test], regular[test])})
    results, predictions = [], []
    for name in SOURCES:
        test = np.flatnonzero(source == name)
        train = np.flatnonzero((source != name) & ~np.isin(groups, groups[test]))
        loso = fit_predict(x, y, train, test)
        regular_auc = auc(y[test], regular[test])
        loso_auc = auc(y[test], loso)
        item = {"source": name, "n": len(test), "groups": len(set(groups[test])),
                "positive": int(y[test].sum()), "negative": int((1-y[test]).sum()),
                "n_train": len(train), "groups_train": len(set(groups[train])),
                "cross_source_group_rows_purged": int((source != name).sum()-len(train)),
                "loso_auc": loso_auc, "ordinary_group_cv_auc": regular_auc,
                "delta_loso_minus_cv": None if loso_auc is None or regular_auc is None else loso_auc-regular_auc,
                "loso_uncertainty": interval(y[test], loso, groups[test], repeats=repeats),
                "ordinary_uncertainty": interval(y[test], regular[test], groups[test], repeats=repeats),
                "paired_delta_uncertainty": interval(y[test], loso, groups[test], other=regular[test], repeats=repeats)}
        results.append(item)
        predictions.extend({"id": str(frame.iloc[i].id), "group_id": str(groups[i]), "source": name,
                            "correct_local": bool(y[i]), "p_correct_local_loso": float(p),
                            "p_correct_local_group_cv": float(regular[i])} for i, p in zip(test, loso))
    fold_aucs = [f["auc"] for f in folds if f["auc"] is not None]
    rates = {}
    for target in ("correct_local", "correct_flash", "correct_pro"):
        if target in frame:
            vals = frame[target]
            known = vals.map(lambda v: type(v) is bool)
            rates[target] = {"n_known": int(known.sum()), "n_missing": int((~known).sum()),
                             "n_correct": int(vals[known].sum()), "n_incorrect": int((vals[known] == False).sum())}
    return {"title": "TRAIN-CV DIAGNOSTIC ONLY — not validation/test", "seed": SEED,
            "target": "correct_local", "n": len(frame), "groups": len(set(groups)),
            "features": "BGE-M3 only; train-fold StandardScaler + fixed C=1 logistic regression",
            "ordinary_folds": folds, "ordinary_fold_auc_mean": float(np.mean(fold_aucs)) if fold_aucs else None,
            "ordinary_fold_auc_sd": float(np.std(fold_aucs, ddof=1)) if len(fold_aucs)>1 else None,
            "uncertainty_method": "95% group bootstrap percentile, conditional on fixed scores; no refitting; paired source-wise delta. No pooled cross-model AUC.",
            "label_counts": rates, "sources": results, "predictions": predictions}


def write_outputs(result, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    output.mkdir(parents=True, exist_ok=True)
    (output / "loso.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)+"\n")
    fig, ax = plt.subplots(figsize=(10, 5))
    for offset, key, uncertainty, label in [(-.12, "loso_auc", "loso_uncertainty", "LOSO (3 sources)"), (.12, "ordinary_group_cv_auc", "ordinary_uncertainty", "Ordinary 5-fold GroupKFold")]:
        for i, row in enumerate(result["sources"]):
            value, ci = row[key], row[uncertainty]["ci95"]
            if value is not None:
                ax.scatter(i+offset, value, color="tab:blue" if offset<0 else "tab:orange", label=label if i==0 else None)
                if ci:
                    ax.vlines(i+offset, ci[0], ci[1], color="tab:blue" if offset<0 else "tab:orange")
    ax.set_xticks(range(4), [f"{r['source']}\nn={r['n']}, groups={r['groups']}" for r in result["sources"]])
    ax.axhline(.5, linestyle="--", color="gray")
    ax.set(ylim=(0, 1), ylabel="AUC correct_local (conditional 95% group-bootstrap CI)", title="TRAIN-CV DIAGNOSTIC ONLY — NOT val/test")
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(output / "train-cv-loso.png", dpi=160)
    plt.close(fig)
    rows = result["sources"]
    ranked = sorted((r for r in rows if r["loso_auc"] is not None), key=lambda r: r["loso_auc"])
    lines = ["# TRAIN-CV diagnostic ONLY — không phải val/test", "", "Chỉ correct_local là mục tiêu; flash/pro gần như toàn đúng nên ít tín hiệu. Không dùng chúng hay source làm feature.",
             "", "|Nguồn|n|Nhóm|Đúng/sai|LOSO AUC|Group-CV AUC|Δ LOSO−CV|", "|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"|{r['source']}|{r['n']}|{r['groups']}|{r['positive']}/{r['negative']}|{r['loso_auc']}|{r['ordinary_group_cv_auc']}|{r['delta_loso_minus_cv']}|")
    if ranked:
        lines += ["", f"Nguồn AUC LOSO thấp nhất quan sát được: {ranked[0]['source']}. Đây chỉ là xếp hạng điểm trên mẫu train hiện có, không chứng minh nguồn khó nhất nói chung.",
                  "Khác biệt ngữ cảnh/ngôn ngữ bài và phân bố đúng/sai có thể liên quan; chưa kiểm định nguyên nhân hay độ khó bài toán."]
    lines += ["", f"5-fold AUC mean={result['ordinary_fold_auc_mean']}, sample SD={result['ordinary_fold_auc_sd']}. SD không phải CI và không mô tả riêng từng nguồn.",
              "CI từng nguồn và Δ có trong loso.json: bootstrap theo group, 1000 lần, có điều kiện trên score đã fit; không bao gồm biến động huấn luyện. Source-wise OOF AUC CV có thể chịu sai khác thang điểm giữa fold; không gộp AUC LOSO giữa nguồn.",
              "LOSO loại cả nhóm trùng nguồn giữ lại khỏi 3 nguồn huấn luyện; scaler chỉ fit train. GroupKFold thường không chia group. Không tune tham số hay dùng val/test. Seed=42.",
              "Cỡ mẫu mỗi nguồn nhỏ và mất cân bằng; CI có thể rộng, nhiều phép so sánh, nhãn train chọn sẵn không đại diện tổng thể. Đây không phải calibration/evaluation độc lập, không chọn threshold hoặc tuyên bố triển khai.",
              "Embeddings có 2995 IDs không nhãn: chỉ hàng khớp 724 ID train được chọn cho fit/evaluation; không mở nhãn/đáp án val/test, không labels-cascade, không mạng/API.",
              "Đường dẫn publish yêu cầu data/processed/audits/2026-12-23/train-cv-ablation/ nằm ngoài phạm vi ghi brief; giữ JSON/PNG/report tại artifact AP8003 để coordinator sao chép sau review.",
              "", "## Label counts", "```json", json.dumps(result['label_counts'], indent=2), "```", "## Input SHA-256", "```json", json.dumps(result['input_sha256'], indent=2), "```"]
    (output / "train-cv-report.md").write_text("\n".join(lines)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    frame, x, hashes = load_inputs()
    result = evaluate(frame, x)
    result["input_sha256"] = hashes
    write_outputs(result, OUTPUT)
    print(json.dumps({"n": result["n"], "groups": result["groups"], "sources": result["sources"]}, indent=2))


if __name__ == "__main__":
    main()
