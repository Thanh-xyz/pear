"""Three-group synthetic size-concentration sensitivity; no dataset or live client."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.benchmark_paired import compare_paired_benchmarks
from examples.benchmark_cluster_degeneracy_offline import exhaustive_reference


WARNING = (
    "SYNTHETIC ONLY, not a real benchmark. Three nominal groups in every scenario; "
    "independence is assumed, not established. Size concentration is not a proven "
    "independent sample count. ID weighting changes the point estimate as well as "
    "the resampling distribution. No population coverage guarantee with three groups."
)
# Locked before sampling: (left correct, right correct, left USD, right USD).
SCHEDULE = {
    "gain": (False, True, .25, .375),
    "neutral": (False, False, .25, .25),
    "loss": (True, False, .25, .125),
}
SIZES = {"balanced": (4, 4, 4), "concentrated": (8, 2, 2),
         "more_ids_same_groups": (16, 2, 2)}


@contextmanager
def offline_guard():
    """Fail closed on network or pandas dataset reads during this example."""
    def denied(*args, **kwargs):
        raise AssertionError("offline synthetic example: network/dataset read forbidden")

    with patch("socket.socket.connect", denied), patch("socket.socket.connect_ex", denied), \
            patch("socket.create_connection", denied), \
            patch.multiple(pd, read_csv=denied, read_json=denied,
                           read_parquet=denied, read_pickle=denied):
        yield


def make_fixture(scenario="balanced"):
    """Fully observed string IDs; only size weights vary, never the group schedule."""
    if scenario not in SIZES:
        raise ValueError("unknown synthetic scenario")
    left, right = [], []
    for (group, (lc, rc, lp, rp)), size in zip(SCHEDULE.items(), SIZES[scenario]):
        for i in range(size):
            row = {"id": f"synthetic-{group}-{i:03d}", "group": group,
                   "correct": lc, "cost_usd": lp}
            left.append(row)
            right.append(dict(row, correct=rc, cost_usd=rp))
    return pd.DataFrame(left), pd.DataFrame(right)


def describe_sizes(left):
    counts = left.groupby("group", sort=True).size()
    shares = counts / counts.sum()
    return {"n_ID": len(left), "n_group": len(counts),
            "group_sizes": {str(k): int(v) for k, v in counts.items()},
            "largest_group_share": float(shares.max()),
            "size_concentration_hhi": float((shares ** 2).sum()),
            "concentration_definition": "sum_g (n_g / n_ID)^2; descriptive, not independent sample size"}


def run_example():
    scenarios = {}
    with offline_guard():
        for name in SIZES:
            left, right = make_fixture(name)
            reference = exhaustive_reference(left, right)
            for metric in ("accuracy", "cost"):
                draws = np.asarray(reference[metric]["draws"])
                reference[metric]["resampling_mean"] = float(draws.mean())
                reference[metric]["resampling_sd"] = float(draws.std(ddof=0))
                reference[metric]["centered_distribution_ci95"] = (
                    np.asarray(reference[metric]["distribution_ci95"])
                    - reference[metric]["delta"]).tolist()
            scenarios[name] = {
                "sizes": describe_sizes(left),
                "comparison": compare_paired_benchmarks(
                    left, right, n_bootstrap=4096, seed=340),
                "reference": reference,
            }
    return {"warning": WARNING, "seed": 340,
            "schedule": {g: {"delta_accuracy": int(rc) - int(lc),
                              "delta_cost_usd": rp - lp}
                         for g, (lc, rc, lp, rp) in SCHEDULE.items()},
            "reference_note": "27 equiprobable ordered whole-group draws; linear finite-list quantiles differ from inverse-CDF distribution percentiles",
            "scenarios": scenarios}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    result = run_example()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "comparison.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(WARNING)
    for name, scenario in result["scenarios"].items():
        print(name, json.dumps(scenario["sizes"], sort_keys=True))
        for metric in ("accuracy", "cost"):
            actual, ref = scenario["comparison"][metric], scenario["reference"][metric]
            print(f"  {metric}: delta={actual['delta']}, "
                  f"MC CI95={[actual['ci95_low'], actual['ci95_high']]}, "
                  f"exact distribution CI95={ref['distribution_ci95']}, "
                  f"resampling SD={ref['resampling_sd']}")


if __name__ == "__main__":
    main()
