"""AP558: denominator witness only; frozen synthetic outcomes, no cache safety claim."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.cache_group_uncertainty import bootstrap_cache_groups

SEED = 42
THETA = 0.95  # inherited illustrative value, not selected/tuned here
# Locked Random(42).randrange(3) schedule: 27 replicates, three draws each.
# Reference uses this literal, NOT production RNG or production metric code.
SCHEDULE = (
    (2, 0, 0), (2, 1, 0), (0, 0, 2), (0, 2, 2), (2, 0, 2),
    (1, 0, 0), (0, 0, 0), (2, 2, 0), (2, 0, 2), (2, 2, 2),
    (1, 0, 1), (2, 1, 0), (0, 2, 1), (1, 1, 0), (0, 1, 0),
    (0, 1, 0), (1, 1, 2), (1, 0, 2), (1, 2, 0), (1, 0, 2),
    (1, 2, 2), (1, 2, 0), (2, 0, 0), (2, 0, 1), (0, 0, 0),
    (1, 1, 1), (2, 1, 0),
)
METRICS = ("hit_rate", "false_hit_rate_all_pairs", "correct_hit_precision",
           "evaluator_false_hit_rate")


def build_fixture(*, all_miss=False):
    """Three authored groups: correct hit, paraphrase-only miss, negative miss."""
    return [
        dict(id="synthetic-a", group_id="a-hit", theta=THETA,
             hit=not all_miss, is_paraphrase=True,
             entry_correct=None if all_miss else True),
        dict(id="synthetic-b", group_id="b-miss", theta=THETA,
             hit=False, is_paraphrase=True, entry_correct=None),
        dict(id="synthetic-c", group_id="c-negative", theta=THETA,
             hit=False, is_paraphrase=False, entry_correct=None),
    ]


def independent_reference(*, all_miss=False):
    """Hand count-table reference specific to this fixture, not a new helper."""
    values = {key: [] for key in METRICS}
    for draw in SCHEDULE:
        # Every selected group contributes one pair. Group 0 is the sole hit;
        # group 2 is the sole negative. No false hits exist in this witness.
        hits = 0 if all_miss else draw.count(0)
        negatives = draw.count(2)
        row = (hits / 3, 0.0, 1.0 if hits else None,
               0.0 if negatives else None)
        for key, value in zip(METRICS, row):
            values[key].append(value)
    return values


def run_example():
    tables = []
    results = {}
    for scenario, all_miss in (("sparse_hit", False), ("all_miss", True)):
        rows = build_fixture(all_miss=all_miss)
        result = bootstrap_cache_groups(rows, theta=THETA,
                                        n_bootstrap=len(SCHEDULE), seed=SEED)
        reference = independent_reference(all_miss=all_miss)
        denominators = dict(zip(METRICS, (3, 3, 0 if all_miss else 1, 1)))
        for metric in METRICS:
            raw = reference[metric]
            valid = [x for x in raw if x is not None]
            ci = np.percentile(valid, [2.5, 97.5]).tolist() if valid else None
            actual = result["metrics"][metric]
            assert actual["n_valid_replicates"] == len(valid)
            assert actual["ci95"] == ci
            tables.append(dict(
                scenario=scenario, metric=metric,
                point_estimate=actual["point_estimate"],
                point_denominator=denominators[metric],
                denominator_unit="pairs" if metric != "correct_hit_precision" else "hits",
                n_bootstrap=len(raw), n_valid_replicates=len(valid),
                undefined_fraction=(len(raw) - len(valid)) / len(raw),
                conditional_ci95=ci,
                zero_filled_ci95=np.percentile(
                    [0.0 if x is None else x for x in raw], [2.5, 97.5]).tolist(),
            ))
        results[scenario] = result
    payload = {"fixture": build_fixture(), "schedule": SCHEDULE}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return dict(source="synthetic", review_status="not_reviewed", seed=SEED,
                fixture_schedule_sha256=digest, results=results, table=tables,
                interpretation="CI conditional on defined replicates; zero filling changes the reported quantity, not a default repair. Not cache safety certification.")


def summary_frame(result):
    """Object dtype preserves Python None in the presentation table."""
    return pd.DataFrame(result["table"], dtype=object)


def plot_validity(result):
    import matplotlib.pyplot as plt

    frame = summary_frame(result)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), layout="constrained")
    labels = ["Hit rate", "False hits / all pairs", "Correct-hit precision", "False hits / negatives"]
    for ax, scenario in zip(axes, ("sparse_hit", "all_miss")):
        part = frame[frame.scenario == scenario]
        valid = np.array(part.n_valid_replicates, dtype=int)
        ax.barh(labels, valid, label="Defined replicates")
        ax.barh(labels, len(SCHEDULE) - valid, left=valid,
                label="Undefined replicates", color="darkorange")
        ax.set(xlim=(0, len(SCHEDULE)), xlabel="Bootstrap replicates (count; total = 27)",
               ylabel="Metric (ratio; unitless)", title=scenario + " | synthetic / not_reviewed")
        ax.legend(loc="lower right", fontsize=8)
    return fig


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, allow_nan=False))
