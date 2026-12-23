"""Frozen synthetic binning diagnostic; no fitting, inference or real labels.

Run from repository root with ``python -m examples.calibration_binning_sensitivity_offline``.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pandas as pd

from eval.plots import compute_reliability_bins


BIN_COUNTS = (1, 2, 4, 8)  # Presentation controls fixed before evaluation.


def make_fixture():
    """Exact binary fractions include endpoints, internal edges and missing y."""
    return {
        "fixture_id": "AP294-binary-fractions-v1",
        "y_prob": [0.0, 0.25, 0.5, 0.75, 1.0, 0.375],
        "y_true": [0, 1, 0, 1, 1, None],
    }


def vector_hash(fixture):
    """Canonical ordered JSON of both vectors, including missing labels."""
    payload = {key: fixture[key] for key in ("y_prob", "y_true")}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def run_control(fixture=None):
    """Call the production metric on identical vectors for every bin count."""
    fixture = make_fixture() if fixture is None else fixture
    before = deepcopy(fixture)
    digest = vector_hash(fixture)
    runs = []
    for n_bins in BIN_COUNTS:
        metrics = compute_reliability_bins(
            fixture["y_true"], fixture["y_prob"], n_bins=n_bins)
        assert fixture == before, "Metric must not mutate its inputs"
        assert vector_hash(fixture) == digest
        runs.append({**metrics, "input_sha256": digest})
    return {
        "manifest": {
            "task_id": "AP294", "synthetic_only": True,
            "review_status": "not_reviewed", "seed": None,
            "generation": "literal vectors; no randomness",
            "bin_counts_fixed_a_priori": list(BIN_COUNTS),
            "selection_policy": "sensitivity only; no best-bin selection",
            "hash_encoding": "UTF-8 canonical sorted compact JSON of y_prob/y_true",
            "input_sha256": digest, "fixture": deepcopy(fixture),
            "metric": "eval.plots.compute_reliability_bins",
        },
        "runs": runs,
    }


def export_control(output_dir, result=None):
    """Export strict JSON and readable summary/long-bin CSV tables."""
    result = run_control() if result is None else result
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "manifest.json").write_text(
        json.dumps(result["manifest"], indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (output_dir / "results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    columns = ("n_bins", "n_total", "n_valid", "n_skipped", "ece", "mce", "brier",
               "input_sha256")
    summary = pd.DataFrame([{key: run[key] for key in columns} for run in result["runs"]])
    bins = pd.DataFrame([
        {"n_bins": run["n_bins"], **bin_row,
         **{key: run[key] for key in ("ece", "mce", "brier", "input_sha256")}}
        for run in result["runs"] for bin_row in run["bins"]
    ])
    summary.to_csv(output_dir / "summary.csv", index=False)
    bins.to_csv(output_dir / "bins.csv", index=False, na_rep="null")
    return summary, bins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    summary, _ = export_control(args.output_dir)
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
