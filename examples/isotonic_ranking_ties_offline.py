"""Synthetic ranking witness; run with python -m examples.isotonic_ranking_ties_offline."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
from itertools import combinations
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.routers.threshold import fit_tier_calibrator


def make_fixtures():
    """Separate synthetic fit/evaluation identities and content; no randomness."""
    def frame(prefix, scores, labels):
        return pd.DataFrame({
            "id": [f"{prefix}-{i}" for i in range(len(scores))],
            "content": [f"synthetic {prefix} item {i}" for i in range(len(scores))],
            "score": scores, "label": labels, "data_kind": "synthetic",
        })
    return (
        frame("fit", [.1, .2, .3, .4, .6, .7, .8, .9], [0, 0, 1, 0, 1, 0, 1, 1]),
        frame("eval", [.35, .45, .55, .65], [0, 1, 0, 1]),
    )


def _vectors(labels, scores):
    y, s = np.asarray(labels), np.asarray(scores, dtype=float)
    if y.ndim != 1 or s.ndim != 1 or y.shape != s.shape:
        raise ValueError("labels/scores must be matching 1D vectors")
    if not np.all(np.isin(y, [0, 1])) or not np.all(np.isfinite(s)):
        raise ValueError("finite scores and binary labels required")
    return y, s


def pair_auc(labels, scores):
    """Reference P(s_positive > s_negative) + 0.5 P(tie); undefined -> None."""
    y, s = _vectors(labels, scores)
    positive, negative = s[y == 1], s[y == 0]
    total = len(positive) * len(negative)
    if not total:
        return None
    credit = sum(float(p > n) + .5 * float(p == n)
                 for p in positive for n in negative)
    return credit / total


def compare_scores(labels, before, after):
    y, raw = _vectors(labels, before)
    _, mapped = _vectors(labels, after)
    pairs = list(combinations(range(len(y)), 2))
    new_ties = [(i, j) for i, j in pairs
                if raw[i] != raw[j] and mapped[i] == mapped[j]]
    auc_before, auc_after = pair_auc(y, raw), pair_auc(y, mapped)
    return {
        "data_kind": "synthetic", "n_rows": len(y),
        "n_positive_negative_pairs": int(sum(y == 1) * sum(y == 0)),
        "new_ties_all_pairs": len(new_ties),
        "new_ties_positive_negative": sum(int(y[i] != y[j]) for i, j in new_ties),
        "order_inversions": sum(int((raw[i] < raw[j] and mapped[i] > mapped[j]) or
                                    (raw[i] > raw[j] and mapped[i] < mapped[j]))
                                for i, j in pairs),
        "auc_before": auc_before, "auc_after": auc_after,
        "auc_delta": None if auc_before is None else auc_after - auc_before,
    }


def run_control(fit=None, evaluation=None):
    default_fit, default_eval = make_fixtures()
    fit = default_fit if fit is None else fit.copy(deep=True)
    evaluation = default_eval if evaluation is None else evaluation.copy(deep=True)
    for column in ("id", "content"):
        if set(fit[column]) & set(evaluation[column]):
            raise ValueError(f"fit/evaluation overlap: {column}")
    if not all((df["data_kind"] == "synthetic").all() for df in (fit, evaluation)):
        raise ValueError("synthetic fixtures only")
    calibrator = fit_tier_calibrator(fit["score"], fit["label"], method="isotonic")
    table = evaluation.rename(columns={"score": "score_before"}).copy()
    # Strict affine control is not Platt: no clipping or saturation on this fixture.
    table["strict_affine"] = .125 + .75 * table["score_before"]
    table["isotonic"] = calibrator.predict(table["score_before"].to_numpy())
    summaries = [{"mapping": name, **compare_scores(
        table["label"], table["score_before"], table[name])}
        for name in ("strict_affine", "isotonic")]
    fixtures = {"fit": fit.to_dict("records"), "evaluation": evaluation.to_dict("records")}
    payload = json.dumps(fixtures, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {
        "manifest": {"task_id": "AP316", "data_kind": "synthetic",
                     "review_status": "not_reviewed", "seed": None,
                     "generation": "literal fixtures; no randomness",
                     "fixtures": fixtures,
                     "fixture_sha256": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
                     "hash_encoding": "UTF-8 sorted compact JSON of fixtures",
                     "fit_api": "src.routers.threshold.fit_tier_calibrator",
                     "calibrator": calibrator.metadata},
        "scores": table.to_dict("records"), "summary": summaries,
    }


def export_control(output_dir, result=None):
    result = run_control() if result is None else deepcopy(result)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for key in ("scores", "summary"):
        pd.DataFrame(result[key]).to_csv(output_dir / f"{key}.csv", index=False, na_rep="null")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(pd.DataFrame(export_control(args.output_dir)["summary"]).to_string(index=False))


if __name__ == "__main__":
    main()
