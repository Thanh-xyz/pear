"""Synthetic policy-completeness witness; no fitting, inference, or file inputs."""
from __future__ import annotations

from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
import math

import numpy as np
import pandas as pd

from eval.simulate import simulate_router
from src.routers.base import Router
from src.routers.threshold import (
    select_threshold_for_target_accuracy,
    select_threshold_under_budget,
)

TIERS = ("local", "flash", "pro")
SPARSE_GRID = (0.0, 0.5, 1.0)
BUDGET_PER_1K = 3.0
TARGET_ACCURACY = 0.95


def build_fixture():
    """Hand-locked scores/correctness/costs, including ties and endpoints."""
    scores = ((0.2, 0.4, 0.1), (0.8, 0.3, 0.9),
              (0.0, 1.0, 0.2), (1.0, 0.4, 0.0))
    correctness = ((False, True, False), (True, False, True),
                   (False, True, True), (True, False, False))
    rows = []
    for i, (score, correct) in enumerate(zip(scores, correctness)):
        row = dict(id=f"synthetic-{i:03d}", question=f"synthetic-{i:03d}",
                   source="synthetic", split="val")
        for tier, s, c, cost in zip(TIERS, score, correct, (0.001, 0.003, 0.006)):
            row.update({f"score_{tier}": s, f"correct_{tier}": c,
                        f"cost_usd_{tier}": cost, f"latency_s_{tier}": None})
        rows.append(row)
    return pd.DataFrame(rows)


class FixtureRouter(Router):
    """Only supply fixed scores; production Router.route performs dispatch."""

    def __init__(self, frame):
        self.scores = {row.question: [getattr(row, f"score_{t}") for t in TIERS]
                       for row in frame.itertuples()}

    def predict_proba(self, questions):
        return np.asarray([self.scores[q] for q in questions])


def reference_thresholds(frame):
    """Cover every >= comparison state in the legal float threshold domain.

    Equality stays eligible; the next representable value removes that score.
    Above 1 is illegal, so never manufacture a post-1 threshold. Including Pro
    scores is harmless even when they cannot change the fallback dispatch.
    """
    scores = set(frame[[f"score_{t}" for t in TIERS]].to_numpy().ravel())
    grid = {0.0, 1.0} | scores
    grid.update(math.nextafter(float(s), math.inf) for s in scores if s < 1)
    return sorted(grid)


def replay(frame, thresholds):
    # Deduplicate here: simulator deliberately rejects repeated thresholds.
    summary, details = simulate_router(FixtureRouter(frame), frame,
                                        sorted(set(thresholds)), measure_overhead=False)
    records = []
    for row in summary.to_dict("records"):
        selected = details[details.threshold.eq(row["threshold"])].sort_values("id")
        records.append(dict(threshold=row["threshold"], accuracy=row["accuracy"],
                            cost_mean_usd=float(selected.cost_usd.mean()),
                            dispatch=tuple(selected.tier_index.astype(int))))
    return pd.DataFrame(records)


def independent_oracle(frame):
    """Enumerate 3**n vectors and solve exact rational interval feasibility.

    Not a threshold sweep or a call to Router: tier 0 requires t<=s0;
    tier 1 requires s0<t<=s1; tier 2 requires max(s0,s1)<t.
    The last case combines eligible Pro and fallback Pro, independent of s2.
    """
    rows = frame.sort_values("id").to_dict("records")
    policies = {}
    for vector in product(range(3), repeat=len(rows)):
        lower, upper, strict = Fraction(0), Fraction(1), False
        for row, tier in zip(rows, vector):
            s0, s1 = (Fraction.from_float(row[f"score_{t}"]) for t in TIERS[:2])
            if tier == 0:
                upper = min(upper, s0)
            else:
                bound = s0 if tier == 1 else max(s0, s1)
                if bound >= lower:
                    lower, strict = bound, True
                if tier == 1:
                    upper = min(upper, s1)
        if lower < upper or (lower == upper and not strict):
            policies[vector] = dict(
                accuracy=sum(row[f"correct_{TIERS[t]}"] for row, t in zip(rows, vector)) / len(rows),
                cost_mean_usd=sum(row[f"cost_usd_{TIERS[t]}"] for row, t in zip(rows, vector)) / len(rows))
    return policies


def select_both(records):
    return {"budget": select_threshold_under_budget(records, BUDGET_PER_1K),
            "target": select_threshold_for_target_accuracy(records, TARGET_ACCURACY)}


def run_example():
    frame = build_fixture()
    canonical = json.dumps(frame.to_dict("records"), sort_keys=True,
                           separators=(",", ":"), allow_nan=False)
    sweeps = {"sparse": replay(frame, SPARSE_GRID),
              "reference": replay(frame, reference_thresholds(frame))}
    oracle = independent_oracle(frame)
    assert set(sweeps["reference"].dispatch) == set(oracle)
    table, selections, witnesses = [], {}, {}
    for name, sweep in sweeps.items():
        selections[name] = select_both(sweep)
        for constraint, result in selections[name].items():
            vector = (None if not result["feasible"] else
                      sweep.loc[sweep.threshold.eq(result["threshold"]), "dispatch"].iloc[0])
            table.append(dict(grid=name, threshold_count=len(sweep),
                              policy_count=sweep.dispatch.nunique(), constraint=constraint,
                              feasible=result["feasible"], accuracy=result["accuracy"],
                              cost_mean_usd=result["cost_mean_usd"],
                              cost_per_1k_usd=result["cost_per_1k_usd"], dispatch=vector))
        witnesses[name] = [dict(dispatch=v, **oracle[v]) for v in sorted(set(sweep.dispatch))]
    return dict(label="synthetic_offline_not_validation_results",
                fixture_sha256=sha256(canonical.encode()).hexdigest(),
                fixture=json.loads(canonical), dispatch_id_order=sorted(frame.id),
                cost_semantics="synthetic USD/query for selected tier; not cumulative or billed",
                budget_per_1k_usd=BUDGET_PER_1K, target_accuracy=TARGET_ACCURACY,
                oracle_policy_count=len(oracle),
                table=json.loads(pd.DataFrame(table).to_json(orient="records")),
                selections=selections, policies=witnesses,
                interpretation="optimal-on-grid is not optimal-over-attainable-policies; "
                "attainable means one shared threshold in [0,1] under this fixed Router/fixture, "
                "not arbitrary per-ID policies or generalization to unseen data")


def main():
    result = run_example()
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
