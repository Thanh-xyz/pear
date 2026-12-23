"""AP507: cost-weighted hit witness; all money and latency are synthetic models.

No provider, dataset, prices or telemetry are loaded. Cache policy is untouched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import sys

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.cache import SemanticCache

SEED = 507
THRESHOLD = 0.95


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()


def make_schedules(seed=SEED):
    """Same per-position costs; only repeat/cost association changes."""
    names = ["alpha", "beta", "gamma", "delta"]
    random.Random(seed).shuffle(names)
    schedules = {}
    for scenario, repeated_group in (("cheap_hits", "cheap"), ("expensive_hits", "expensive")):
        rows = []
        for group, cost, latency in (("cheap", 0.001, 10.0), ("expensive", 0.009, 90.0)):
            for position in range(4):
                slot = position % 2 if group == repeated_group else position
                identity = f"{group} {names[slot]}"
                # Distinct text for repeats forces a semantic rather than exact hit.
                wording = "paraphrase" if group == repeated_group and position >= 2 else "original"
                rows.append({"request_id": f"request-{len(rows)}", "group": group,
                             "identity": identity, "question": f"synthetic {identity} {wording}",
                             "counterfactual_solve_usd": cost,
                             "counterfactual_solve_ms": latency})
        schedules[scenario] = rows
    return schedules


def run_replay(*, seed=SEED, overhead_usd=0.0001, overhead_ms=1.0):
    for name, value in (("overhead_usd", overhead_usd), ("overhead_ms", overhead_ms)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError(f"{name} must be finite and nonnegative")
    schedules = make_schedules(seed)
    identities = sorted({r["identity"] for rows in schedules.values() for r in rows})
    vectors = {key: np.eye(len(identities))[i] for i, key in enumerate(identities)}
    ledger, summaries = [], []
    for scenario, requests in schedules.items():
        mapping = {r["question"]: vectors[r["identity"]] for r in requests}
        cache = SemanticCache(threshold=THRESHOLD, encoder=lambda text: mapping[text])
        initial_size = len(cache)
        records = []
        for request in requests:
            lookup = cache.get(request["question"])
            if not lookup.hit:
                cache.put(request["question"], "synthetic answer", "pro")
            solve = 0.0 if lookup.hit else request["counterfactual_solve_usd"]
            solve_ms = 0.0 if lookup.hit else request["counterfactual_solve_ms"]
            records.append({**request, "scenario": scenario, "hit": lookup.hit,
                            # Every question text is unique in this fixture;
                            # any hit necessarily takes the semantic path.
                            "lookup_kind": "semantic" if lookup.hit else None,
                            "actual_solve_usd": solve, "overhead_usd": overhead_usd,
                            "actual_total_usd": solve + overhead_usd,
                            "avoided_solve_usd": request["counterfactual_solve_usd"] - solve,
                            "overhead_ms": overhead_ms, "actual_total_ms": solve_ms + overhead_ms,
                            "review_status": "not_reviewed"})
        frame = pd.DataFrame(records)
        baseline = math.fsum(frame.counterfactual_solve_usd)
        actual = math.fsum(frame.actual_total_usd)
        avoided = math.fsum(frame.avoided_solve_usd)
        overhead = math.fsum(frame.overhead_usd)
        savings = baseline - actual
        assert math.isclose(savings, avoided - overhead, abs_tol=1e-15)
        summaries.append({"scenario": scenario, "requests": len(frame),
                          "hits": cache.hits, "misses": cache.misses,
                          "initial_cache_size": initial_size, "final_cache_size": len(cache),
                          "hit_rate": cache.hit_rate, "baseline_usd": baseline,
                          "actual_usd": actual, "avoided_usd": avoided,
                          "overhead_usd": overhead, "savings_usd": savings,
                          "savings_fraction": savings / baseline,
                          "cost_weighted_hit_rate": avoided / baseline,
                          "naive_hit_rate_estimate_usd": cache.hit_rate * baseline - overhead})
        ledger.extend(records)
    return {"task_id": "AP507", "seed": seed, "fixture_sha256": digest(schedules),
            "assumptions": {"cost_latency": "modeled synthetic; not API measurements",
                            "baseline": "solve every request at modeled Pro cost; no cache overhead",
                            "overhead": "fixed per request, includes lookup and amortized insertion",
                            "cache": "cold isolated cache per scenario; fake orthogonal encoder",
                            "threshold": THRESHOLD, "api_price_usd": None},
            "ledger": ledger, "summary": summaries}


def plot_summary(summary):
    """Plot totals and hit denominator without mixing units on one axis."""
    import matplotlib.pyplot as plt

    frame = pd.DataFrame(summary).set_index("scenario")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), constrained_layout=True)
    (frame[["hit_rate", "cost_weighted_hit_rate"]] * 100).plot.bar(ax=axes[0], rot=0)
    axes[0].set(ylabel="Percent (%)", xlabel="Synthetic schedule",
                title="Hits / 8 requests vs avoided / baseline USD", ylim=(0, 100))
    frame[["baseline_usd", "actual_usd", "savings_usd"]].plot.bar(ax=axes[1], rot=0)
    axes[1].set(ylabel="Modeled USD per 8 requests", xlabel="Synthetic schedule",
                title="Same hit rate, different modeled savings")
    axes[1].set_ylim(bottom=0)
    return fig


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    result = run_replay()
    text = json.dumps(result, indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return result


if __name__ == "__main__":
    main()
