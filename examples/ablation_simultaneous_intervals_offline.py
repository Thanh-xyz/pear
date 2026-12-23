"""AP510: fixed-family synthetic accuracy intervals; no fitting or selection."""
from __future__ import annotations

import argparse
import hashlib
import json
from numbers import Integral, Real
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 510
VARIANTS = ("embedding_manual", "embedding_source", "embedding_manual_source")


def make_fixture():
    """Unequal-size clusters, complete paired boolean correctness, invented only."""
    rng = np.random.default_rng(SEED)
    rows = []
    for group, size in enumerate([2, 3, 4, 5, 2, 6, 3, 5, 4, 2, 6, 4]):
        for j in range(size):
            baseline = bool(rng.random() < 0.6)
            outcomes = [bool(rng.random() < (0.8 if baseline else p))
                        for p in (0.35, 0.25, 0.45)]
            rows.append({"id": f"toy-{group:02d}-{j}", "group_id": f"g{group:02d}",
                         "baseline": baseline, **dict(zip(VARIANTS, outcomes)),
                         "review_status": "not_reviewed"})
    return pd.DataFrame(rows)


def simultaneous_intervals(frame, variants=VARIANTS, *, alpha=0.05,
                           seed=SEED, n_resamples=4000):
    """Row-weighted cluster bootstrap of a fixed family of variant-minus-baseline deltas.

    Sample G groups with replacement per draw. Repeat all rows of each sampled
    group, including multiplicities; use that SAME draw across the whole family.
    Quantiles use numpy's linear interpolation. Bands are not clipped to [-1, 1].
    Approximate bootstrap intervals, not finite-sample simultaneous guarantees.
    """
    variants = tuple(variants)
    if not variants or any(not isinstance(v, str) or not v.strip() for v in variants):
        raise ValueError("variants must be a nonempty sequence of column names")
    if len(set(variants)) != len(variants) or set(variants) & {"id", "group_id", "baseline"}:
        raise ValueError("variant names must be unique and distinct from identity/baseline")
    if isinstance(alpha, bool) or not isinstance(alpha, Real) or not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1")
    for name, value, minimum in (("seed", seed, 0), ("n_resamples", n_resamples, 2)):
        if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
            raise ValueError(f"invalid {name}")
    required = ["id", "group_id", "baseline", *variants]
    if (not isinstance(frame, pd.DataFrame) or frame.empty
            or frame.columns.duplicated().any() or not set(required) <= set(frame)):
        raise ValueError("nonempty DataFrame with unique required columns expected")
    for col in ("id", "group_id"):
        if any(not isinstance(x, str) or not x.strip() for x in frame[col]):
            raise ValueError(f"invalid {col}")
    if frame.id.duplicated().any() or frame.group_id.nunique() < 2:
        raise ValueError("unique IDs and at least two groups required")
    for col in ("baseline", *variants):
        if any(not isinstance(x, (bool, np.bool_)) for x in frame[col]):
            raise ValueError("complete boolean correctness required; missing is not incorrect")
    # Canonical identities make seeded draws invariant to input row ordering.
    ordered = frame[required].sort_values(["group_id", "id"]).reset_index(drop=True)
    values = ordered[list(variants)].to_numpy(dtype=float)
    baseline = ordered.baseline.to_numpy(dtype=float)
    differences = values - baseline[:, None]
    delta = differences.mean(axis=0)
    groups = [part.index.to_numpy() for _, part in ordered.groupby("group_id", sort=True)]
    rng = np.random.default_rng(seed)
    draws = np.empty((n_resamples, len(variants)))
    for b in range(n_resamples):
        indices = np.concatenate([groups[i] for i in rng.integers(len(groups), size=len(groups))])
        draws[b] = differences[indices].mean(axis=0)
    lower, upper = np.quantile(draws, [alpha / 2, 1 - alpha / 2], axis=0, method="linear")
    maxima = np.abs(draws - delta).max(axis=1)
    radius = float(np.quantile(maxima, 1 - alpha, method="linear"))
    table = pd.DataFrame({"variant": variants, "baseline_accuracy": baseline.mean(),
                          "variant_accuracy": values.mean(axis=0), "delta_accuracy": delta,
                          "pairwise_low": lower, "pairwise_high": upper,
                          "simultaneous_low": delta - radius,
                          "simultaneous_high": delta + radius,
                          "simultaneous_radius": radius})
    # Canonical hash includes every analyzed correctness outcome, independent of family order.
    canonical = ordered[["id", "group_id", "baseline", *sorted(variants)]].to_json(orient="records")
    metadata = {"fixture_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
                "n_rows": len(ordered), "n_groups": len(groups), "n_variants": len(variants),
                "alpha": float(alpha), "seed": int(seed), "n_resamples": int(n_resamples),
                "weighting": "equal weight per row; denominator = sampled row count, not group count",
                "family": sorted(variants), "quantile_method": "linear",
                "warning": "SYNTHETIC only; approximate bootstrap, no exact finite-sample coverage guarantee; no winner"}
    return {"table": table, "bootstrap": pd.DataFrame(draws, columns=variants),
            "metadata": metadata}


def plot_intervals(result):
    """Show every prespecified contrast in percentage points, not ranked by score."""
    import matplotlib.pyplot as plt

    table = result["table"]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    positions = np.arange(len(table))
    for offset, low, high, label, color in (
        (-0.10, "pairwise_low", "pairwise_high", "Pairwise percentile CI", "tab:blue"),
        (0.10, "simultaneous_low", "simultaneous_high", "Simultaneous centered-max band", "tab:orange"),
    ):
        y = positions + offset
        ax.hlines(y, table[low] * 100, table[high] * 100, color=color, label=label, linewidth=3)
        ax.plot(table.delta_accuracy * 100, y, "o", color=color)
    ax.axvline(0, color="black", linestyle="--", linewidth=1)
    ax.set(yticks=positions, yticklabels=table.variant,
           xlabel="Delta accuracy vs baseline (percentage points)", ylabel="Prespecified variant",
           title=f"SYNTHETIC: all {len(table)} contrasts; alpha={result['metadata']['alpha']}")
    ax.legend(loc="best", fontsize=8)
    ax.grid(axis="x", alpha=0.25)
    fig.text(0.02, 0.01, f"Row-weighted; {result['metadata']['n_rows']} rows / "
             f"{result['metadata']['n_groups']} groups; shared group draws; no winner", fontsize=9)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = simultaneous_intervals(make_fixture())
    args.output_dir.mkdir(parents=True, exist_ok=True)
    result["table"].to_csv(args.output_dir / "intervals.csv", index=False)
    (args.output_dir / "metadata.json").write_text(json.dumps(result["metadata"], indent=2) + "\n")
    print(result["table"].to_string(index=False))
    print(json.dumps(result["metadata"], sort_keys=True))


if __name__ == "__main__":
    main()
