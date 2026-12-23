"""SYNTHETIC three-head correctness calibration diagnostic; never fits a model."""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pandas as pd

from eval.plots import compute_reliability_bins, plot_reliability_diagram

TIERS = ("local", "flash", "pro")
COMPOSITIONS = {"balanced": (1, 1, 1), "local_heavy": (3, 1, 1)}
N_BINS = 4  # Fixed presentation choice, not selected using outcomes.


def make_fixture():
    """Eight complete questions and one missing-data probe, all literal values."""
    rows = []
    for i in range(8):
        outcomes = (0, int(i < 4), int(i < 2))
        for tier, outcome in zip(TIERS, outcomes):
            rows.append(dict(question_id=f"synthetic-{i:02}", tier=tier,
                             score=0.25, outcome=outcome))
    rows.extend([
        dict(question_id="synthetic-missing", tier="local", score=0.25, outcome=None),
        dict(question_id="synthetic-missing", tier="flash", score=None, outcome=1),
        dict(question_id="synthetic-missing", tier="pro", score=None, outcome=None),
    ])
    return rows


def fixture_hash(rows):
    """Hash canonical question–tier records, independent of input row order."""
    ordered = sorted(rows, key=lambda r: (r["question_id"], r["tier"]))
    raw = json.dumps(ordered, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def run_control(rows=None):
    rows = make_fixture() if rows is None else deepcopy(rows)
    if {r["tier"] for r in rows} - set(TIERS):
        raise ValueError("Unknown tier")
    if len({(r["question_id"], r["tier"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate question–tier identity")
    rows = sorted(rows, key=lambda r: (r["question_id"], r["tier"]))
    runs = []
    for scenario, multiplicities in COMPOSITIONS.items():
        groups = {tier: [r for r in rows if r["tier"] == tier] * copies
                  for tier, copies in zip(TIERS, multiplicities)}
        groups["pooled"] = [r for tier in TIERS for r in groups[tier]]
        for tier, group in groups.items():
            metrics = compute_reliability_bins(
                [r["outcome"] for r in group], [r["score"] for r in group], N_BINS)
            runs.append(dict(scenario=scenario, tier=tier,
                             unit="question-tier copies", n_questions=len({r["question_id"] for r in group}),
                             missing_score=sum(r["score"] is None for r in group),
                             missing_outcome=sum(r["outcome"] is None for r in group),
                             **metrics))
    return {"manifest": dict(task_id="AP515", synthetic_only=True,
                             review_status="not_reviewed", seed=None,
                             generation="literal fixture; no randomness",
                             fixture_sha256=fixture_hash(rows),
                             hash_encoding="sorted question_id/tier; compact sorted UTF-8 JSON",
                             n_questions=len({r["question_id"] for r in rows}),
                             n_question_tier_pairs=len(rows), n_bins=N_BINS,
                             compositions=COMPOSITIONS,
                             metric="eval.plots.compute_reliability_bins",
                             interpretation="Independent P(correct per tier); not a class distribution"),
            "runs": runs}


def tables(result):
    summary = pd.DataFrame([{k: v for k, v in r.items() if k != "bins"}
                            for r in result["runs"]])
    bins = pd.DataFrame([dict(scenario=r["scenario"], tier=r["tier"],
                              unit=r["unit"], **b) for r in result["runs"] for b in r["bins"]])
    return summary, bins


def export_control(output_dir, result=None):
    result = run_control() if result is None else result
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    summary, bins = tables(result)
    summary.to_csv(out / "summary.csv", index=False, na_rep="null")
    bins.to_csv(out / "bins.csv", index=False, na_rep="null")
    curves = {f"{r['tier']} / {r['scenario']} pairs": r for r in result["runs"]
              if r["scenario"] == "balanced" or r["tier"] == "pooled"}
    plot_reliability_diagram(curves, out / "reliability.png", show_counts=True,
                             title="SYNTHETIC correctness heads: question-tier copies\nMissing pairs excluded; no fit / threshold selection")
    return summary, bins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    summary, _ = export_control(args.output_dir)
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
