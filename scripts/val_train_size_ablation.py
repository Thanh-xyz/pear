"""AP9405: frozen BGE-M3 + LR, grouped train prefixes, assigned validation only."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import train_cv_data_size as cv
from scripts import cascade_val_panel as panel
import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits


OUTPUT = cv.ROOT / "data/processed/audits/2026-12-26/val-train-size"
REPORT = cv.ROOT / "data/processed/autopilot/20261222-sol2/artifacts/AP9405/report.md"
BOOT_SEED = 20261226
TRAIN_SHA = "e3b249c4cc21dd79d59dafe810023c903a04995276967b01d83dfcc4e5281515"
MANIFEST_SHA = "d71ac50186146e753c291c930359954a373dca3d0f9fa93db25cb27f5ffaa1ab"
APGR_REASON = ("Cascade skips strong outcomes; no observed all-strong endpoint or full "
               "strong_call_share [0,1] curve. No imputation or extrapolation.")


def member_hash(ids):
    canonical = json.dumps(sorted(ids), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_inputs():
    # Reuse CV's manifest, matrix, unique-ID and train-label checks, not its OOF fits.
    train, x, hashes = cv.load_inputs()
    manifest = cv.EMBED / "emb_manifest.json"
    for path, expected in ((cv.LABELS, TRAIN_SHA), (manifest, MANIFEST_SHA)):
        if hashes[str(path.relative_to(cv.ROOT))] != expected:
            raise ValueError(f"Input pin mismatch: {path.name}")
    val, excluded = panel.load_cascade_val_panel()
    for path in (panel.DATASET, panel.EXPORT, panel.PLAN):
        hashes[str(path.relative_to(cv.ROOT))] = cv.sha256(path)

    # The diagnostic labels have no split column. Verify their identity against
    # the same pinned parent used by the cascade panel before treating them as train.
    with panel.DATASET.open(encoding="utf-8") as stream:
        parent = {r["id"]: r for r in map(json.loads, stream) if r["split"] == "train"}
    for row in train.itertuples():
        if any(parent.get(row.id, {}).get(k) != getattr(row, k)
               for k in ("group_id", "source", "question")):
            raise ValueError("Train identity or split mismatch")
    train = train.assign(split="train")

    ids = json.loads((cv.EMBED / "emb_bge-m3_ids.json").read_text())
    positions = pd.Index(ids).get_indexer(val.id)
    if (positions < 0).any():
        raise ValueError("Missing validation embedding IDs")
    matrix = np.load(cv.EMBED / "emb_bge-m3.npy", mmap_mode="r", allow_pickle=False)
    xv = pd.DataFrame(matrix[positions], index=val.id, dtype=np.float64)
    return train, val, pd.DataFrame(x, index=train.id), xv, excluded, hashes


def check_inputs(train, val, x, xv):
    for frame, features, split in ((train, x, "train"), (val, xv, "val")):
        if (frame.empty or frame.columns.has_duplicates or frame.id.duplicated().any()
                or not frame.split.eq(split).fillna(False).all()):
            raise ValueError("Invalid split or duplicate IDs")
        for key in ("id", "group_id"):
            if not frame[key].map(lambda v: isinstance(v, str) and bool(v.strip())).all():
                raise ValueError(f"Invalid {key}")
        if (not features.index.equals(pd.Index(frame.id)) or features.columns.has_duplicates
                or not features.shape[1] or not np.isfinite(features.to_numpy()).all()):
            raise ValueError("Invalid embedding alignment or values")
        if not frame.correct_local.map(lambda v: isinstance(v, (bool, np.bool_))).all():
            raise ValueError("Missing or nonboolean correct_local")
        if frame.correct_local.nunique() != 2:
            raise ValueError(f"Need both classes in {split}")
    if not x.columns.equals(xv.columns):
        raise ValueError("Feature column alignment mismatch")
    if not val.status.eq("assigned").fillna(False).all():
        raise ValueError("Only assigned validation rows allowed")
    for key in ("id", "group_id"):
        if set(train[key]).intersection(val[key]):
            raise ValueError(f"Train/val {key} leakage")


def prefixes(train, seed):
    """Round up groups as in eval.ablation, never round or sample rows."""
    groups = np.random.default_rng(seed).permutation(sorted(train.group_id.unique()))
    for fraction in cv.FRACTIONS:
        yield groups[:math.ceil(len(groups) * fraction)]


def fit_curve(train, val, x, xv, *, repeats=1000):
    check_inputs(train, val, x, xv)
    groups = set(train.group_id)
    y = val.correct_local.to_numpy(dtype=int)
    val_hash = member_hash(val.id)
    records, predictions = [], []
    with threadpool_limits(limits=1):
        for seed in cv.SEEDS:
            previous = set()
            for frac, prefix in zip(cv.FRACTIONS, prefixes(train, seed), strict=True):
                selected = set(prefix)
                if not (previous <= selected <= groups and len(selected) == math.ceil(frac * len(groups))):
                    raise ValueError("Invalid or non-nested group prefix")
                previous = selected
                subset = train.loc[train.group_id.isin(selected)]
                if subset.correct_local.nunique() != 2:
                    raise ValueError(f"Need both classes in subset {seed}/{frac}")
                model = LogisticRegression(C=1.0, solver="lbfgs", max_iter=2000, random_state=seed)
                model.fit(x.loc[subset.id].to_numpy(), subset.correct_local.to_numpy(dtype=int))
                if model.n_iter_.max() >= model.max_iter:
                    raise RuntimeError("Logistic regression did not converge")
                scores = model.predict_proba(xv.to_numpy())[:, 1]
                predictions.append(scores)
                records.append(dict(fraction=frac, seed=seed, n_train=len(subset),
                                    n_groups=len(selected), train_ids_sha256=member_hash(subset.id),
                                    train_groups_sha256=member_hash(selected), n_val=len(val),
                                    val_ids_sha256=val_hash, auc_local=cv.auc(y, scores)))

    # Singleton seed axis: get each fit's AUC on the SAME cluster draws, then
    # average across seeds within each draw (not a pooled or ensemble score).
    draws = cv.bootstrap_auc(y, np.asarray(predictions)[:, None, :], val.group_id.to_numpy(),
                             repeats=repeats, seed=BOOT_SEED)
    table = pd.DataFrame(records)
    table["ci_low"], table["ci_high"] = np.quantile(draws, [.025, .975], axis=0)
    summary = []
    for frac, rows in table.groupby("fraction"):
        low, high = np.quantile(draws[:, rows.index].mean(axis=1), [.025, .975])
        summary.append(dict(fraction=frac, mean_auc_local=rows.auc_local.mean(),
                            ci_low=low, ci_high=high))
    return table, pd.DataFrame(summary), len(draws)


def plot_curve(table, summary, path):
    fig = Figure(figsize=(8, 5), layout="constrained")
    ax = fig.subplots()
    for seed, rows in table.groupby("seed"):
        ax.plot(rows.fraction * 100, rows.auc_local, ".--", alpha=.55, label=f"seed {seed}")
    pct = summary.fraction * 100
    ax.fill_between(pct, summary.ci_low, summary.ci_high, color="navy", alpha=.12,
                    label="95% val-group bootstrap CI (mean)")
    ax.plot(pct, summary.mean_auc_local, "o-", color="navy", label="Mean AUC")
    ax.set(xticks=pct, xlabel="Labeled train groups (%)", ylabel="Validation ROC AUC",
           title=f"BGE-M3 + logistic regression | correct_local | assigned val n={table.n_val.iloc[0]}")
    ax.legend(fontsize=8, ncol=2)
    fig.savefig(path, dpi=150)


def run(output=OUTPUT, *, repeats=1000):
    train, val, x, xv, excluded, hashes = load_inputs()
    table, summary, valid = fit_curve(train, val, x, xv, repeats=repeats)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    table.to_csv(output / "by_seed.csv", index=False)
    summary.to_csv(output / "curve.csv", index=False)
    plot_curve(table, summary, output / "learning_curve.png")
    metadata = dict(
        target="correct_local", model="frozen normalized BGE-M3 + LR(C=1, lbfgs, max_iter=2000)",
        train_n=len(train), train_groups=train.group_id.nunique(), train_positive=int(train.correct_local.sum()),
        assigned_n=len(val), val_groups=val.group_id.nunique(), val_positive=int(val.correct_local.sum()),
        val_ids_sha256=member_hash(val.id), excluded_n=len(excluded),
        excluded_status=excluded.status.value_counts().to_dict(), excluded_ids_sha256=member_hash(excluded.id),
        seeds=cv.SEEDS, fractions=cv.FRACTIONS, sampling="ceil(fraction * groups), seeded sorted-group prefixes",
        membership_hash="SHA256 of sorted compact UTF-8 JSON string array",
        bootstrap=dict(seed=BOOT_SEED, requested=repeats, valid=valid,
                       method="paired val groups with replacement, two-class draws, percentile 95%, fixed fits"),
        apgr=None, apgr_reason=APGR_REASON, input_sha256=hashes,
        output_sha256={name: cv.sha256(output / name) for name in ("by_seed.csv", "curve.csv", "learning_curve.png")},
    )
    (output / "audit.json").write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return summary, metadata


if __name__ == "__main__":
    curve, audit = run()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(f"""# AP9405 — kích thước train và AUC correct_local trên validation

Tái lập offline: `.venv/bin/python scripts/val_train_size_ablation.py`.
Kết quả: `{OUTPUT.relative_to(cv.ROOT)}`. `by_seed.csv` ghi số dòng, nhóm, hash thành viên,
AUC và CI từng lần fit; `curve.csv` và `learning_curve.png` tóm tắt theo tỷ lệ.
`audit.json` (SHA256 {cv.sha256(OUTPUT / 'audit.json')}) lưu hash input/output và cấu hình.

Train chẩn đoán {audit['train_n']} dòng / {audit['train_groups']} nhóm, {audit['train_positive']} đúng local.
Mỗi seed {cv.SEEDS} xáo trộn danh sách nhóm đã sắp rồi lấy tiền tố lồng nhau, làm tròn lên.
Giữ nguyên {audit['model']}; không fit biến đổi trên val, không chọn threshold hay thay router.
Panel val cố định {audit['assigned_n']} assigned / {audit['val_groups']} nhóm, {audit['val_positive']} đúng local;
loại {audit['excluded_n']} ({audit['excluded_status']}). Test chỉ đi qua kiểm toàn vẹn của loader, không đánh giá.

```text
{curve.to_string(index=False)}
```

Trung bình AUC từng seed, không phải AUC ensemble. CI 95% percentile từ
{audit['bootstrap']['valid']}/{audit['bootstrap']['requested']} lần lấy lại nguyên nhóm val có hoàn lại,
dùng chung lượt cho mọi fit, không bao gồm bất định huấn luyện. Mức 100% dùng cùng tập train.
Không suy rộng ra nhãn thiếu hay toàn bộ train. APGR = null: thiếu kết quả strong khi cascade
skip, không có đường cong đủ [0,1]; không nội suy nhãn hoặc ngoại suy endpoint.
""", encoding="utf-8")
    print(curve.to_string(index=False))
