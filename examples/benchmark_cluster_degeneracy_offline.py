"""Synthetic dependence sensitivity only; no data, model client or network."""
import argparse
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.benchmark_paired import compare_paired_benchmarks


WARNING = (
    "SYNTHETIC ONLY — not a real benchmark. One group gives a degenerate CI, "
    "not population certainty; more IDs within it do not add independent groups. "
    "Independence is assumed for the synthetic multi-group scenario, not inferred."
)


def make_fixture(*, multiple_groups=False, copies=1):
    """Same unique IDs and outcomes in both scenarios; only synthetic groups differ."""
    if type(copies) is not int or copies < 1:
        raise ValueError("copies must be a positive integer")
    left, right = [], []
    for copy in range(copies):
        for i in range(4):
            group = f"synthetic-{i // 2}" if multiple_groups else "synthetic-only-group"
            row = {"id": f"synthetic-{copy:03d}-{i}", "group": group,
                   "correct": False, "cost_usd": .25}
            left.append(row)
            right.append(dict(row, correct=i < 2, cost_usd=.375 if i < 2 else .125))
    return pd.DataFrame(left), pd.DataFrame(right)


def exhaustive_reference(left, right):
    """Enumerate all G**G ordered choices, duplicating whole groups explicitly.

    Tiny fully observed fixtures only (at most three groups). Report both linear
    sample quantiles and inverse-CDF percentiles of the exact finite distribution.
    These differ for tiny enumerations; Monte Carlo linear quantiles approximate
    distribution percentiles, not the linear interpolation of four support draws.
    """
    pairs = left.merge(right, on=["id", "group"], suffixes=("_l", "_r"),
                       validate="one_to_one")
    if len(pairs) != len(left) or len(pairs) != len(right):
        raise ValueError("reference requires fully matched fixtures")
    groups = sorted(pairs["group"].unique())
    if not 1 <= len(groups) <= 3:
        raise ValueError("reference requires one to three groups")
    choices = list(product(groups, repeat=len(groups)))
    samples = {"accuracy": [], "cost": []}
    for choice in choices:
        rows = pd.concat([pairs[pairs["group"] == group] for group in choice])
        samples["accuracy"].append(float((rows.correct_r.astype(int)
                                          - rows.correct_l.astype(int)).mean()))
        samples["cost"].append(float((rows.cost_usd_r - rows.cost_usd_l).mean()))
    result = {"group_choices": [list(choice) for choice in choices]}
    for metric, draws in samples.items():
        column = "correct" if metric == "accuracy" else "cost_usd"
        delta = (pairs[f"{column}_r"].astype(float)
                 - pairs[f"{column}_l"].astype(float)).mean()
        result[metric] = {
            "delta": float(delta), "draws": draws,
            "linear_ci95": np.quantile(draws, [.025, .975]).tolist(),
            "distribution_ci95": np.quantile(draws, [.025, .975],
                                              method="inverted_cdf").tolist(),
        }
    return result


def run_example():
    scenarios = {}
    for name, multiple, copies in (("one_group", False, 1),
                                    ("two_assumed_independent_groups", True, 1),
                                    ("more_ids_same_one_group", False, 20)):
        left, right = make_fixture(multiple_groups=multiple, copies=copies)
        scenarios[name] = {
            "comparison": compare_paired_benchmarks(left, right, n_bootstrap=4096, seed=329),
            "reference": exhaustive_reference(left, right),
            "warning": WARNING,
        }
    return {"warning": WARNING, "scenarios": scenarios}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    result = run_example()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "comparison.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(WARNING)
    for name, scenario in result["scenarios"].items():
        for metric in ("accuracy", "cost"):
            row = scenario["comparison"][metric]
            print(f"{name}/{metric}: n_eligible_pairs={row['n_eligible_pairs']} "
                  f"n_eligible_groups={row['n_eligible_groups']} delta={row['delta']} "
                  f"CI95=[{row['ci95_low']}, {row['ci95_high']}]")


if __name__ == "__main__":
    main()
