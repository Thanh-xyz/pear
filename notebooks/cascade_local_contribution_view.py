"""Presentation-only paired views; the serial offline harness owns runtime rules."""
from copy import deepcopy

import pandas as pd

from examples.cascade_local_contribution_offline import CONFIGS, TIERS, totals


def filter_table(frame, *, ident="all", config="all"):
    """Filter cached results without rerunning the scoped, serial-only harness."""
    mask = pd.Series(True, index=frame.index)
    if ident != "all":
        mask &= frame.id.eq(ident)
    if config != "all" and "config" in frame:
        mask &= frame.config.eq(config)
    return deepcopy(frame.loc[mask].reset_index(drop=True))


def ledger_tables(payload):
    calls, reconciliation = [], []
    for run in payload["runs"]:
        ledger = run["ledger"]
        row = next(r for r in payload["rows"]
                   if (r["id"], r["config"]) == (run["id"], run["config"]))
        summary = totals(ledger)
        reconciliation.append(dict(
            id=run["id"], config=run["config"],
            ledger_matches_trace=summary == totals(run["trace"]),
            ledger_matches_row=all(row[key] == value for key, value in summary.items()),
            calls_count=len(ledger)))
        for call in ledger:
            calls.append(dict(id=run["id"], config=run["config"], tier=call["tier"],
                              vote=call["vote"], response=call["response"],
                              cost_usd=call["meta"].get("cost_usd"),
                              latency_s=call["meta"].get("latency_s")))
    return pd.DataFrame(calls, dtype=object), pd.DataFrame(reconciliation)


def tier_vote_counts(ledger):
    """Include true zero calls in absent tiers, but never zero-fill telemetry."""
    index = pd.MultiIndex.from_product(
        [CONFIGS, TIERS, range(3)], names=["config", "tier", "vote"])
    return ledger.groupby(["config", "tier", "vote"]).size().reindex(
        index, fill_value=0).rename("calls_count").reset_index()


def delta_table(pairs):
    result = pairs[["id", "delta_two_minus_three_cost_usd",
                    "delta_two_minus_three_latency_s"]].copy()
    result["delta_two_minus_three_correctness"] = [
        None if a is None or b is None else int(b) - int(a)
        for a, b in zip(pairs.three_tier_correct, pairs.two_tier_correct)]
    return result


def plot_deltas(deltas):
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(17, 5), constrained_layout=True)
    for ax, metric, unit in zip(axes, ("cost_usd", "latency_s", "correctness"),
                                ("synthetic USD", "synthetic seconds (serial sum)",
                                 "correct answers per ID (0 or 1)")):
        field = "delta_two_minus_three_" + metric
        known = deltas[field].notna()
        positions = list(range(len(deltas)))
        ax.bar([i for i, ok in enumerate(known) if ok],
               deltas.loc[known, field].astype(float), label="known paired delta")
        for i, ok in enumerate(known):
            if not ok:
                ax.annotate("unknown", (i, .04), xycoords=("data", "axes fraction"),
                            rotation=90, ha="center")
        ax.axhline(0, color="black", linewidth=.8)
        ax.set_xticks(positions, deltas.id, rotation=65, ha="right")
        ax.set_xlabel("paired synthetic scenario ID")
        ax.set_ylabel("two_tier - three_tier / " + unit)
        ax.set_title(f"{metric}: known {int(known.sum())}/{len(deltas)}; "
                     f"unknown {int((~known).sum())}")
        ax.legend()
    return fig, axes
