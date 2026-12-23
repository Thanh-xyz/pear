"""AP451 synthetic witness, shared by notebook/tests; no production changes.

AP6044 explicitly includes this helper in its write/review scope.  This does
not retroactively authorize AP451's original out-of-scope file creation.
The fixed transforms below are an illustrative change of score scale, not
calibration fitted using evaluation targets.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from examples.loso_single_class_offline import run_example
from examples.loso_manifest_offline import content_hash
from examples.source_stratified_auc_offline import analyze_auc

SEED = 451
# Locked before fitting; no evaluation-label-dependent selection or calibration.
TRANSFORMS = {f"synthetic-{letter}": (0.1, offset)
              for letter, offset in zip("ABCD", (0.0, 0.25, 0.5, 0.75), strict=True)}


def build_witness():
    rows = []
    for letter, size in zip("ABCD", (4, 6, 8, 10), strict=True):
        source = f"synthetic-{letter}"
        for i in range(size):
            target = i % 2
            x = [-1., 1., 2., -2.][i] if letter == "A" else 2 * target - 1 + i * .005
            rows.append(dict(id=f"{source}-{i:02d}", group_id=f"group-{source}-{i:02d}",
                             source=source, question=f"Invented {source} item {i}",
                             target=target, x=x))
    fixture = pd.DataFrame(rows)
    fitted = run_example(frame=fixture, seed=SEED)
    scores = pd.DataFrame(fitted["oof"]).rename(columns={"score": "score_before"})
    scores["fold"] = scores.source
    scores["model"] = "fresh-scaler-logistic-excluding-" + scores.source
    scores["slope"] = scores.source.map(lambda s: TRANSFORMS[s][0])
    scores["offset"] = scores.source.map(lambda s: TRANSFORMS[s][1])
    scores["score_after"] = scores.slope * scores.score_before + scores.offset
    scores["review_status"] = "not_reviewed"
    analyses, folds, summaries, components = {}, [], [], []
    for scenario in ("before", "after"):
        frame = scores[["id", "source", "target"]].assign(score=scores[f"score_{scenario}"])
        analysis = analyze_auc(frame)
        analyses[scenario] = analysis
        for row in analysis["per_source"]:
            folds.append(dict(scenario=scenario, fold=row["source"], n_eval=row["rows"],
                              n_positive=row["positives"], n_negative=row["negatives"],
                              positive_negative_pairs=row["positives"] * row["negatives"], auc=row["auc"]))
        per = pd.DataFrame(analysis["per_source"])
        summaries.append(dict(scenario=scenario, macro_fold_auc=analysis["macro_source_auc"],
                              row_weighted_fold_auc=float(np.average(per.auc, weights=per.rows)),
                              within_pair_weighted_auc=analysis["components"]["within"]["auc"],
                              pooled_oof_auc=analysis["pooled_auc"], n_eval=len(scores),
                              total_pairs=analysis["total_pairs"]))
        for kind, values in analysis["components"].items():
            components.append(dict(scenario=scenario, kind=kind, **values))
    folds, summary, components = map(pd.DataFrame, (folds, summaries, components))
    assert np.allclose(folds.query("scenario == 'before'").auc,
                       folds.query("scenario == 'after'").auc)
    assert np.isclose(summary.macro_fold_auc.iloc[0], summary.macro_fold_auc.iloc[1])
    assert not np.isclose(summary.pooled_oof_auc.iloc[0], summary.pooled_oof_auc.iloc[1])
    for _, group in scores.groupby("fold"):
        assert group.sort_values("score_before").id.tolist() == group.sort_values("score_after").id.tolist()
    assert analyses["before"]["components"]["within"] == analyses["after"]["components"]["within"]
    assert analyses["before"]["components"]["between"] != analyses["after"]["components"]["between"]
    payload = dict(seed=SEED, synthetic_only=True, review_status="not_reviewed",
                   fixture_sha256=content_hash(fixture.to_dict("records")),
                   transforms=TRANSFORMS, scores=scores.to_dict("records"),
                   folds=folds.to_dict("records"), summary=summary.to_dict("records"),
                   components=components.to_dict("records"), analyses=analyses,
                   fitted_report=fitted)
    return payload, scores, folds, summary, components


def plot_witness(scores, summary):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), layout="constrained")
    colors = {0: "tab:blue", 1: "tab:orange"}
    for target in (0, 1):
        group = scores.loc[scores.target.eq(target)]
        axes[0].scatter(group.score_before, group.score_after, c=colors[target],
                        label=f"Lớp {target}: n={len(group)}", alpha=.8)
    axes[0].set(xlabel="Điểm trước (không đơn vị)", ylabel="Điểm sau (không đơn vị)",
                title="Cùng 28 ID; biến đổi riêng 4 model/fold", xlim=(0, 1), ylim=(0, 1))
    axes[0].legend()
    x = np.arange(2)
    for delta, key, label in ((-.18, "macro_fold_auc", "Macro: 4 fold, trọng số bằng nhau"),
                              (.18, "pooled_oof_auc", "Pooled: 196 cặp dương–âm")):
        axes[1].bar(x + delta, summary[key], width=.36, label=label)
    axes[1].set(xticks=x, xticklabels=["Trước", "Sau"], ylim=(0, 1),
                xlabel="Biến đổi đơn điệu riêng fold", ylabel="ROC AUC (tỷ lệ, 0–1)",
                title="SYNTHETIC ONLY / not_reviewed")
    axes[1].legend(loc="lower left", fontsize=8)
    return fig, axes
