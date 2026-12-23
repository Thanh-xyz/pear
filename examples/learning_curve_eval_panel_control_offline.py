"""AP518: frozen-score, synthetic evaluation-composition control, not model training."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

FRACTIONS = (0.1, 0.25, 0.5, 1.0)


def content_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    allow_nan=False).encode()).hexdigest()


def build_fixture():
    """Predeclared adversarial panels; scores never depend on train fraction.

    Each pair is a group, with one negative and one positive. No real split,
    held-out labels, fitting, threshold selection or sampling is involved.
    """
    rows = []

    def pair(group, negative, positive):
        for label, score in (("0", negative), ("1", positive)):
            rows.append(dict(id=f"{group}-{label}", group_id=group, target=label,
                             score=score, review_status="not_reviewed"))

    pair("common-a", .4, .3)
    pair("common-b", .6, .7)
    common = [row["id"] for row in rows]
    panels = {}
    for fraction, (negative, positive) in zip(
            FRACTIONS, ((.95, .05), (.65, .35), (.35, .65), (.05, .95)), strict=True):
        start = len(rows)
        for index in range(2):
            pair(f"level-{int(fraction * 100)}-{index}", negative, positive)
        panels[fraction] = common + [row["id"] for row in rows[start:]]
    return pd.DataFrame(rows), panels


def analyze_panels(fixture, panels):
    """Align by unique ID, then evaluate moving panels and their intersection.

    Input is a single frozen ID -> (group, target, score) table, not one score
    table per level. All hashes use ID-sorted records, independent of row order.
    Undefined ROC AUC is None with a reason (never substituted by 0 or 0.5).
    """
    required = {"id", "group_id", "target", "score"}
    if not fixture.columns.is_unique or not required.issubset(fixture.columns):
        raise ValueError("Unique required columns: id, group_id, target, score")
    frame = fixture.copy(deep=True)
    for column in ("id", "group_id"):
        if not frame[column].map(lambda x: isinstance(x, str) and bool(x.strip())).all():
            raise ValueError(f"Nonempty string required: {column}")
    if frame.id.duplicated().any():
        raise ValueError("Duplicate fixture ID")
    if not frame.target.isin(["0", "1"]).all():
        raise ValueError("Binary string targets required")
    if not frame.score.map(lambda x: isinstance(x, (int, float, np.number))
                           and not isinstance(x, (bool, np.bool_))).all():
        raise ValueError("Numeric scores required")
    if not np.isfinite(frame.score.to_numpy(dtype=float)).all():
        raise ValueError("Finite scores required")
    if set(panels) != set(FRACTIONS):
        raise ValueError("Exactly 10/25/50/100% panels required")
    normalized = {}
    for fraction in FRACTIONS:
        ids = list(panels[fraction])
        if any(not isinstance(item, str) for item in ids):
            raise ValueError("Panel IDs must be strings")
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate panel ID")
        if not set(ids).issubset(set(frame.id)):
            raise ValueError("Unknown panel ID")
        normalized[fraction] = sorted(ids)
    common = sorted(set.intersection(*(set(ids) for ids in normalized.values())))
    frame = frame.sort_values("id").set_index("id", drop=False)
    frozen = frame[["id", "group_id", "target", "score"]].to_dict("records")
    metrics, manifests = [], []
    for fraction in FRACTIONS:
        for mode, ids in (("changing_panel", normalized[fraction]), ("common_panel", common)):
            panel = frame.loc[ids]
            reason = ("empty_panel" if panel.empty else
                      "single_class" if panel.target.nunique() < 2 else None)
            auc = None if reason else float(roc_auc_score(panel.target.astype(int), panel.score))
            counts = panel.target.value_counts()
            metrics.append(dict(fraction=fraction, panel=mode, auc=auc,
                                status="undefined" if reason else "defined", reason=reason,
                                n_samples=len(panel), n_groups=panel.group_id.nunique(),
                                n_negative=int(counts.get("0", 0)),
                                n_positive=int(counts.get("1", 0))))
            members = panel[["id", "group_id"]].to_dict("records")
            manifests.append(dict(fraction=fraction, panel=mode, ids=ids,
                                  group_ids=sorted(panel.group_id.unique().tolist()),
                                  members=members, membership_sha256=content_hash(members),
                                  scores_sha256=content_hash(panel[["id", "score"]].to_dict("records"))))
    return dict(task_id="AP518", schema_version=1, synthetic_only=True,
                review_status="not_reviewed", seed=None,
                seed_reason="Deterministic predeclared fixture; no random sampling",
                fractions=list(FRACTIONS), frozen_scores_sha256=content_hash(frozen),
                common_ids=common, metrics=metrics, manifests=manifests,
                warning="Not a real model learning curve: no training is performed. "
                        "Changing evaluation composition alone changes ROC AUC. "
                        "A common panel controls composition, not all learning-curve confounders.")


def run_example(output_dir=None):
    report = analyze_panels(*build_fixture())
    if output_dir is not None:
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "replay.json").write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        pd.DataFrame(report["metrics"]).to_csv(directory / "metrics.csv", index=False,
                                               na_rep="undefined")
    return report


def plot_control(report):
    import matplotlib.pyplot as plt

    table = pd.DataFrame(report["metrics"])
    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    for mode, group in table.groupby("panel", sort=False):
        ax.plot(group.fraction * 100, group.auc, marker="o", label=mode.replace("_", " "))
    ax.set(xlabel="Nominal train fraction (%) — no training performed",
           ylabel="ROC AUC (unitless)", ylim=(0, 1), xticks=[10, 25, 50, 100],
           title="Frozen predictor: evaluation composition can mimic learning")
    ax.legend(title="Evaluation panel")
    ax.text(.02, .97, "Changing: n=8 (4+/4−); common: n=4 (2+/2−) per level",
            transform=ax.transAxes, va="top", fontsize=9)
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    report = run_example(args.output_dir)
    print(json.dumps({key: report[key] for key in
                      ("task_id", "frozen_scores_sha256", "metrics", "warning")}))


if __name__ == "__main__":
    main()
