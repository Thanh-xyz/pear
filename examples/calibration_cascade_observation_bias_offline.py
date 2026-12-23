"""SYNTHETIC oracle versus observed-slot reliability; no fitting or live calls."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from eval.plots import compute_reliability_bins

TIERS = ("local", "flash", "pro")
N_BINS = 4  # Fixed before comparison, identical edges for both estimands.


def make_fixture():
    """Eight literal, complete oracle questions, independent correctness scores."""
    return pd.DataFrame([
        dict(question_id=f"synthetic-{i}", p_local=0.5, correct_local=int(i < 4),
             p_flash=0.75, correct_flash=int(i < 6),
             p_pro=0.875, correct_pro=int(i < 7))
        for i in range(8)
    ])


def observation_view(fixture, *, fully_observed=False):
    """Create a separate nullable view; never impute an unobserved outcome.

    This is an oracle simulation of correctness-driven collection, not a router
    able to know correctness at inference time.
    """
    view = fixture.copy(deep=True)
    masks = {
        "local": pd.Series(True, index=view.index),
        "flash": view.correct_local.eq(0),
        "pro": view.correct_local.eq(0) & view.correct_flash.eq(0),
    }
    for tier in TIERS:
        observed = masks[tier] | fully_observed
        view[f"observed_{tier}"] = observed
        for prefix in ("p", "correct"):
            column = f"{prefix}_{tier}"
            view[column] = view[column].astype(float).where(observed)
    return view


def run_control(fixture=None, *, fully_observed=False):
    fixture = make_fixture() if fixture is None else fixture.copy(deep=True)
    fixture = fixture.sort_values("question_id").reset_index(drop=True)
    if fixture.empty or fixture.question_id.duplicated().any():
        raise ValueError("Expected nonempty unique synthetic question IDs")
    for tier in TIERS:
        if not fixture[f"correct_{tier}"].isin([0, 1]).all():
            raise ValueError("Oracle correctness must be complete binary values")
        scores = fixture[f"p_{tier}"]
        if not (scores.notna() & scores.between(0, 1)).all():
            raise ValueError("Oracle probabilities must be complete and in [0, 1]")
    view = observation_view(fixture, fully_observed=fully_observed)
    summaries, bins = [], []
    for tier in TIERS:
        total = len(fixture)
        observed = int(view[f"observed_{tier}"].sum())
        summary = dict(synthetic_only=True, tier=tier, n_total=total,
                       n_observed=observed, n_unobserved=total - observed,
                       observation_rate=observed / total)
        for scope, frame in (("oracle_all", fixture), ("observed_only", view)):
            metric = compute_reliability_bins(
                frame[f"correct_{tier}"], frame[f"p_{tier}"], N_BINS)
            for key in ("n_valid", "n_skipped", "brier", "ece", "mce"):
                summary[f"{scope}_{key}"] = metric[key]
            bins.extend(dict(synthetic_only=True, tier=tier, scope=scope, **b)
                        for b in metric["bins"])
        summaries.append(summary)
    raw = fixture.to_json(orient="records", double_precision=15)
    manifest = dict(task_id="AP526", synthetic_only=True, review_status="not_reviewed",
                    fixture_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                    hash_encoding="question_id sorted pandas records JSON, precision 15",
                    n_questions=len(fixture), n_bins=N_BINS,
                    fully_observed=fully_observed, seed=None,
                    generation="literal deterministic fixture", usage=None, cost=None,
                    metric="eval.plots.compute_reliability_bins",
                    estimands={"oracle_all": "all synthetic questions",
                               "observed_only": "questions conditional on tier observation"})
    return {"summary": pd.DataFrame(summaries), "bins": pd.DataFrame(bins),
            "observed_slots": view, "manifest": manifest}


def export_control(output_dir):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    result = run_control()
    for name in ("summary", "bins", "observed_slots"):
        result[name].to_csv(out / f"{name}.csv", index=False, na_rep="null")
    control = run_control(fully_observed=True)
    control["summary"].to_csv(out / "full_observation_control.csv", index=False)
    (out / "manifest.json").write_text(
        json.dumps(result["manifest"], indent=2, allow_nan=False) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = export_control(args.output_dir)
    print("SYNTHETIC ONLY: oracle_all is unavailable from real cascade labels")
    print(result["summary"].to_string(index=False))


if __name__ == "__main__":
    main()
