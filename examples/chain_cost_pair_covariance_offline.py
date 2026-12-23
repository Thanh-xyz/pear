"""Synthetic paired-mean cost witness; run with python -m examples.chain_cost_pair_covariance_offline."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from eval.chain_paired_bootstrap import compare_chain_paired_bootstrap


SEED = 541
N_BOOTSTRAP = 2000
LIMITATION = (
    "Synthetic hypothetical USD, not billing or model prices; no API or real labels. "
    "Neither panel establishes that C2-mix is cheaper. Accuracy and latency are unknown."
)


def fixed_fixture() -> dict:
    """Two possible worlds, not a recommendation to permute observed IDs.

    Eight independent synthetic problem families have two dependent variants each.
    The group manifest and C2 costs stay fixed; only C2-mix's ID assignment changes.
    """
    panels = {}
    assignments = {
        "neighbor_pairs": [2, 1, 4, 3, 6, 5, 8, 7],
        "reverse_pairs": [8, 7, 6, 5, 4, 3, 2, 1],
    }
    for panel, right_costs in assignments.items():
        records, manifest = [], []
        for group, (left, right) in enumerate(zip(range(1, 9), right_costs)):
            for variant in range(2):
                identity = f"family-{group}-variant-{variant}"
                manifest.append(dict(split="synthetic", id=identity, group=f"family-{group}"))
                for config, cost in (("C2", left), ("C2-mix", right)):
                    records.append(dict(split="synthetic", id=identity, config=config,
                                        cost_usd=cost, correct=None,
                                        final_text="synthetic ungraded log"))
        panels[panel] = dict(records=records, group_manifest=manifest)
    return panels


def analyze_panel(records, group_manifest, *, seed=SEED, n_bootstrap=N_BOOTSTRAP):
    """Check the variance identity BEFORE calling the existing grouped bootstrap.

    This is a fixture analysis, not a replacement general-purpose evaluator.
    Costs are aligned by (split, verbatim ID), never by input row position.
    """
    frame = pd.DataFrame(records)
    paired = frame.pivot(index=["split", "id"], columns="config", values="cost_usd")
    paired = paired.reset_index().merge(pd.DataFrame(group_manifest),
                                      on=["split", "id"], validate="one_to_one")
    if len(paired) != 16 or paired[["C2", "C2-mix", "group"]].isna().any().any():
        raise ValueError("expected the complete 16-ID synthetic paired panel")
    x, y = paired["C2"].to_numpy(float), paired["C2-mix"].to_numpy(float)
    delta = y - x
    # Direct centered sums are independent of the bootstrap implementation.
    denominator = len(x) - 1
    var_left = float(np.sum((x - x.mean()) ** 2) / denominator)
    var_right = float(np.sum((y - y.mean()) ** 2) / denominator)
    covariance = float(np.sum((x - x.mean()) * (y - y.mean())) / denominator)
    variance_delta = float(np.sum((delta - delta.mean()) ** 2) / denominator)
    variance_identity = var_left + var_right - 2 * covariance
    if not np.isclose(variance_delta, variance_identity, rtol=1e-12, atol=1e-12):
        raise AssertionError("paired variance/covariance identity failed")

    paired["delta"] = delta
    grouped = paired.groupby("group", sort=True)["delta"]
    if not (grouped.size() == 2).all() or not (grouped.nunique() == 1).all():
        raise ValueError("fixture requires two identical-cost variants per family")
    group_means = grouped.mean().to_numpy()
    # Exact conditional variance of this equal-size cluster bootstrap mean:
    # G independent draws from the empirical G group means, averaged together.
    exact_bootstrap_mean_variance = float(np.var(group_means, ddof=0) / len(group_means))
    result = compare_chain_paired_bootstrap(
        records, left_config="C2", right_config="C2-mix", group_manifest=group_manifest,
        seed=seed, n_bootstrap=n_bootstrap,
    )
    cost = result["rows"][0]["bootstrap"]["cost"]
    return dict(
        n_rows=len(paired), n_log_rows=len(records), n_groups=len(group_means),
        mean_delta=float(delta.mean()), left_mean=float(x.mean()), right_mean=float(y.mean()),
        sample_variance_left=var_left, sample_variance_right=var_right,
        sample_covariance=covariance, sample_variance_delta=variance_delta,
        variance_from_covariance=variance_identity,
        exact_cluster_bootstrap_mean_variance=exact_bootstrap_mean_variance,
        ci95_low=cost["ci95_low"], ci95_high=cost["ci95_high"],
        bootstrap_cost=cost, seed=seed, n_bootstrap=n_bootstrap,
    )


def run_example(*, seed=SEED, n_bootstrap=N_BOOTSTRAP) -> dict:
    rows = [dict(panel=name, **analyze_panel(**panel, seed=seed, n_bootstrap=n_bootstrap))
            for name, panel in fixed_fixture().items()]
    return dict(
        version="chain-cost-pair-covariance-v1", rows=rows,
        definitions={
            "delta": "C2-mix minus C2, ID-weighted mean of paired costs",
            "n_rows": "matched IDs per panel; n_log_rows counts both configurations",
            "variance": "sample variance/covariance of ID-level costs, ddof=1, USD squared",
            "interval": "existing whole-family percentile bootstrap, 95%; no split/mode pooling",
            "groups": "8 explicit synthetic problem families, 2 dependent variants each",
            "exact_variance": "conditional bootstrap mean variance, not an estimated real-population variance",
            "not_AP517": "mean paired cost delta, neither difference of marginal p95 nor p95 of paired deltas",
        }, limitation=LIMITATION,
    )


def main() -> None:
    print(json.dumps(run_example(), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
