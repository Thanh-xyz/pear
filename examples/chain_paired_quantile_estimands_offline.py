"""AP517: synthetic paired quantile estimands; no chain execution or network."""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from eval.chain_comparison import compare_chain_logs

SEED = 517
N_BOOTSTRAP = 999
DELTA_QUANTILES = "Q95(B) - Q95(A) [ms]"
QUANTILE_DELTAS = "Q95(B - A) [ms]"
LIMITATION = ("Synthetic assigned latency, not measured model latency. Linear empirical "
              "percentiles (h=(n-1)*p); whole-group percentile bootstrap, ID-weighted "
              "within each draw. Illustrative uncertainty only, not calibrated coverage "
              "or a real-chain superiority claim. Cost/accuracy/Verify unknown.")


def fixed_fixture():
    """Eight immutable IDs; unequal groups demonstrate whole-cluster sampling."""
    a = [100, 100, 100, 100, 100, 100, 1000, 1000]
    b = [1000, 100, 100, 100, 100, 100, 100, 100]
    groups = ["g0", "g0", "g0", "g1", "g1", "g2", "g2", "g3"]
    records, manifest = [], []
    for i, (x, y, group) in enumerate(zip(a, b, groups)):
        scope = dict(split="synthetic", id=f"q{i:02d}", mode="full")
        manifest.append(dict(scope, group=group))
        for config, ms in (("C0", x), ("C1", x + 50), ("C2", x + 100),
                           ("C2-mix", y)):
            records.append(dict(scope, config=config, latency_s=ms / 1000,
                                final_text="synthetic", review_status="not_reviewed"))
    return records, manifest


def fixture_hash(records, manifest):
    payload = json.dumps(dict(records=records, manifest=manifest), sort_keys=True,
                         separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def analyze(records, manifest, *, left_config="C0", right_config="C2-mix",
            n_bootstrap=N_BOOTSTRAP, seed=SEED):
    """Require complete unique pairs in exactly one split/mode; reuse public audit.

    Select G groups with replacement, retaining ALL IDs and multiplicities in
    each chosen group on BOTH sides. Recompute each marginal Q95, then subtract.
    This is not a bootstrap of Q95 of request-level changes.
    """
    if type(n_bootstrap) is not int or n_bootstrap < 2:
        raise ValueError("n_bootstrap must be an integer >= 2")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    records, manifest = list(records), list(manifest)
    compared = compare_chain_logs(records, left_config=left_config,
                                  right_config=right_config)
    if compared["n_left_only"] or compared["n_right_only"]:
        raise ValueError("missing pair: identical ID/split/mode sets required")
    pairs = compared["pairs"]
    if not pairs or len({(p["split"], p["mode"]) for p in pairs}) != 1:
        raise ValueError("exactly one nonempty split/mode scope required; no pooling")
    group_index = {}
    for row in manifest:
        for name in ("split", "id", "group"):
            if not isinstance(row.get(name), str) or not row[name].strip():
                raise ValueError("manifest fields must be nonempty strings")
        mode = row.get("tutor_mode", row.get("mode"))
        if mode not in (None, "full", "hint"):
            raise ValueError("invalid manifest mode")
        if "mode" in row and "tutor_mode" in row and row["mode"] != row["tutor_mode"]:
            raise ValueError("conflicting manifest mode")
        key = (row["split"], row["id"], mode)
        if key in group_index:
            raise ValueError("duplicate manifest identity")
        group_index[key] = row["group"]
    assigned = []
    for pair in pairs:
        key = pair["split"], pair["id"], pair["mode"]
        if key not in group_index:
            raise ValueError("missing manifest identity")
        if pair["left_latency_s"] is None or pair["right_latency_s"] is None:
            raise ValueError("missing latency: no imputation or silent complete-case filter")
        assigned.append(group_index[key])
    a = np.array([p["left_latency_s"] for p in pairs]) * 1000
    b = np.array([p["right_latency_s"] for p in pairs]) * 1000
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError("latency conversion to ms must be finite")
    groups = sorted(set(assigned))
    indices = [np.flatnonzero(np.array(assigned) == g) for g in groups]
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(n_bootstrap):
        sample = np.concatenate([indices[j] for j in rng.integers(len(groups), size=len(groups))])
        draws.append(float(np.quantile(b[sample], .95, method="linear") -
                           np.quantile(a[sample], .95, method="linear")))
    qa, qb = np.quantile(a, .95, method="linear"), np.quantile(b, .95, method="linear")
    ci = np.quantile(draws, [.025, .975], method="linear")
    return dict(left_config=left_config, right_config=right_config,
                split=pairs[0]["split"], mode=pairs[0]["mode"],
                n_questions=len(pairs), n_groups=len(groups),
                q95_a_ms=float(qa), q95_b_ms=float(qb),
                delta_quantiles_ms=float(qb - qa),
                quantile_deltas_ms=float(np.quantile(b - a, .95, method="linear")),
                delta_quantiles_ci95_ms=ci.tolist(), bootstrap_draws_ms=draws,
                seed=seed, n_bootstrap=n_bootstrap,
                percentile_method="linear; h=(n-1)*p", unit="ms",
                resampling="G whole groups with replacement; paired sides; ID-weighted",
                limitation=LIMITATION)


def run_example():
    records, manifest = fixed_fixture()
    results = [analyze(records, manifest, right_config=c) for c in ("C1", "C2", "C2-mix")]
    table = pd.DataFrame([{
        "A": r["left_config"], "B": r["right_config"],
        "questions (pairs)": r["n_questions"], "groups": r["n_groups"],
        "Q95(A) [ms]": r["q95_a_ms"], "Q95(B) [ms]": r["q95_b_ms"],
        DELTA_QUANTILES: r["delta_quantiles_ms"],
        QUANTILE_DELTAS: r["quantile_deltas_ms"],
        "CI95 low: Q95(B)-Q95(A) [ms]": r["delta_quantiles_ci95_ms"][0],
        "CI95 high: Q95(B)-Q95(A) [ms]": r["delta_quantiles_ci95_ms"][1],
    } for r in results])
    return dict(table=table, results=results, fixture_sha256=fixture_hash(records, manifest))


def plot_results(table):
    """Full names and units distinguish the estimands; CI only on first one."""
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(11, 5), layout="constrained")
    x = np.arange(len(table))
    ax.bar(x - .2, table[DELTA_QUANTILES], .4, label=DELTA_QUANTILES)
    ax.bar(x + .2, table[QUANTILE_DELTAS], .4, label=QUANTILE_DELTAS)
    for i, row in table.iterrows():
        lo = row["CI95 low: Q95(B)-Q95(A) [ms]"]
        hi = row["CI95 high: Q95(B)-Q95(A) [ms]"]
        ax.vlines(i - .2, lo, hi, color="black", linewidth=2,
                  label="95% whole-group bootstrap CI: Q95(B)-Q95(A)" if i == 0 else None)
        ax.hlines([lo, hi], i - .25, i - .15, color="black")
    ax.axhline(0, color="black", linewidth=.7)
    ax.set_xticks(x, [f"{b} vs C0" for b in table["B"]])
    ax.set_xlabel("B vs A=C0; same 8 paired questions / 4 whole groups per comparison")
    ax.set_ylabel("Latency estimand (ms); B minus A")
    ax.set_title("Synthetic only: Q95(B)-Q95(A) is not Q95(B-A)")
    ax.legend(fontsize=8, loc="upper left")
    return fig


if __name__ == "__main__":
    output = run_example()
    print(output["table"].to_string(index=False))
    print("fixture_sha256:", output["fixture_sha256"])
    print(LIMITATION)
