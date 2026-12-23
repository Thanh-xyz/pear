"""AP362 presentation only: derive selection/accounting tables from AP321 traces."""
from pathlib import Path
from hashlib import sha256

import pandas as pd

from examples import chain_stopping_selection_offline as harness


def build_view(cases=harness.TAPE, oracle=harness.ORACLE):
    result = harness.run_example(cases=cases, oracle=oracle)
    trace = pd.DataFrame([
        {"id": run["id"], "budget": run["budget"], "step": step["step"],
         "round": 0 if step["step"] == "analyze" else step["attempt"],
         "latency_s": step["latency_s"], "cost_usd": step["cost_usd"]}
        for run in result["runs"] for step in run["result"]["traces"]
    ])
    # Summaries are presentation of production traces; never infer missing as zero.
    steps = []
    for (budget, round_, step), group in trace.groupby(["budget", "round", "step"], sort=True):
        known = group["latency_s"].dropna()
        steps.append({"budget": budget, "round": round_, "step": step,
                      "ids": sorted(group["id"].tolist()), "n_calls": len(group),
                      "latency_known": len(known), "latency_unknown": len(group)-len(known),
                      "mean_latency_s": known.mean() if len(known) == len(group) else None,
                      "p50_known_latency_s": known.quantile(.5) if len(known) else None,
                      "p95_known_latency_s": known.quantile(.95) if len(known) else None,
                      "cost_usd": None})
    step_table = pd.DataFrame(steps)
    difficulty = {case.id: case.difficulty for case in cases}
    reached = []
    for (budget, round_), group in trace[trace.step == "verify"].groupby(["budget", "round"]):
        ids = sorted(group.id.tolist())
        reached.append({"budget": budget, "round": round_, "ids": ids,
                        "n_observed": len(ids), "n_initial": len(cases),
                        "coverage": len(ids)/len(cases),
                        "easy": sum(difficulty[id_] == "easy" for id_ in ids),
                        "hard": sum(difficulty[id_] == "hard" for id_ in ids)})
    return {"result": result, "trace": trace, "observed": pd.DataFrame(result["observed"]),
            "paired": pd.DataFrame(result["paired"]), "steps": step_table,
            "reached": pd.DataFrame(reached), "histogram": pd.DataFrame(result["histogram"])}


def provenance(view, root):
    return {"task_id": "AP362", "source_task_id": "AP321", "seed": None,
            "seed_note": "Deterministic locked tape; no random sampling",
            "review_status": "not_reviewed", "latency_unit": "synthetic tape seconds, not wall-clock",
            "cost_usd": None, "tape_sha256": view["result"]["tape_sha256"],
            "oracle_sha256": view["result"]["oracle_sha256"],
            "source_sha256": sha256((Path(root)/"examples/chain_stopping_selection_offline.py").read_bytes()).hexdigest(),
            "view_sha256": sha256(Path(__file__).read_bytes()).hexdigest()}


def plot_view(view):
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 2, figsize=(13, 9), constrained_layout=True)
    observed = view["observed"]
    labels = [f"retry={r.budget}, loops={r.verify_loops}\nn={r.n}" for r in observed.itertuples()]
    axes[0, 0].bar(labels, observed.mean_latency_s, label="Selected stopping-group mean")
    axes[0, 0].set(xlabel="Retry budget / final Verify loops (disjoint groups at budget 1)",
                   ylabel="Mean total latency (synthetic s / ID)", title="Selection is not a speed effect")
    reached = view["reached"]
    labels = [f"retry={r.budget}, round={r.round}\nn={r.n_observed}/{r.n_initial}" for r in reached.itertuples()]
    axes[0, 1].bar(labels, reached.easy, label="easy IDs")
    axes[0, 1].bar(labels, reached.hard, bottom=reached.easy, label="hard IDs")
    axes[0, 1].set(xlabel="Reached Verify round / initial IDs", ylabel="Number of observed IDs", title="Surviving population changes")
    steps = view["steps"].query("budget == 1 and round > 0")
    for step, group in steps.groupby("step"):
        axes[1, 0].plot(group["round"], group.mean_latency_s, marker="o", label=step)
    axes[1, 0].set(xticks=[1, 2], xlabel="Reached round (6 then 4 IDs; retry budget=1)",
                   ylabel="Mean step latency (synthetic s / call)", title="Step tape times stay fixed")
    hist = view["histogram"]
    for budget, group in hist.groupby("budget"):
        axes[1, 1].bar(group.verify_loops + (budget-.5)*.3, group.n, width=.3, label=f"retry budget={budget}, N=6")
    axes[1, 1].set(xticks=[1, 2], xlabel="Final number of Verify rounds", ylabel="Number of IDs", title="Verify-round histogram (not retries)")
    for ax in axes.flat:
        ax.set_ylim(bottom=0)
        ax.legend(fontsize=8)
    return fig, axes
