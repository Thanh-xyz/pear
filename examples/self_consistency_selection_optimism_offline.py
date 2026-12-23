"""Frozen policy search / independent synthetic confirmation; no live clients.

Run: .venv/bin/python -m examples.self_consistency_selection_optimism_offline
All routing and acceptance diagnostics come from existing project helpers.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json

import numpy as np
import pandas as pd

from eval.self_consistency_diagnostics import analyze_self_consistency_trace
from src.routers.cascade import TIERS, run_self_consistency_cascade

SEED = 522
TEMPERATURE = 0.7
TIE_BREAK = "accuracy descending, calls_total ascending, frozen candidate rank ascending"


@dataclass(frozen=True)
class Policy:
    k: int
    min_votes: int

    @property
    def policy_id(self):
        return f"k{self.k}-v{self.min_votes}"


# Ordered BEFORE generating either panel; baseline is not chosen from outcomes.
CANDIDATES = (Policy(1, 1), Policy(3, 2), Policy(3, 3), Policy(5, 3), Policy(5, 5))
BASELINE = Policy(3, 2)


def fixture(seed=SEED):
    """Same categorical DGP, independent RNG children; one question per group.

    Each question has five frozen responses at each tier. Policies share tape
    prefixes (paired comparisons), but panels share neither RNG stream nor IDs.
    Gold is external to voting. Synthetic tier correctness probabilities are
    construction parameters, NEVER confidence inferred from majority votes.
    """
    panels = []
    streams = np.random.SeedSequence(seed).spawn(2)
    for (panel, n), stream in zip((("selection", 12), ("confirmation", 240)), streams):
        rng = np.random.default_rng(stream)
        for i in range(n):
            tape = {}
            for tier, p in zip(TIERS, (0.58, 0.68, 0.78)):
                tape[tier] = ["42" if rng.random() < p else str(rng.choice((10, 20, 30)))
                              for _ in range(5)]
            panels.append({"panel": panel, "question_id": f"{panel}-q{i:03}",
                           "group_id": f"{panel}-g{i:03}", "gold": "42",
                           "tape": tape, "review_status": "not_reviewed"})
    return pd.DataFrame(panels)


def fixture_hash(frame):
    payload = json.dumps(frame.to_dict("records"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def validate_panels(frame):
    required = {"panel", "question_id", "group_id", "gold", "tape", "review_status"}
    if not required <= set(frame.columns) or set(frame.panel) != {"selection", "confirmation"}:
        raise ValueError("two nonempty named panels and required columns needed")
    if frame[list(required)].isnull().any().any():
        raise ValueError("fixture fields must not be null")
    if not frame.question_id.is_unique or (frame.groupby("group_id").size() != 1).any():
        raise ValueError("fixture requires one unique question per independent group")
    if not all(isinstance(g, str) and g for g in frame.gold):
        raise ValueError("gold must remain nonempty strings")


def replay_panel(frame, policy):
    """Fresh fake client per question/policy; never reuse a consumed iterator."""
    if frame.empty or frame.panel.nunique() != 1:
        raise ValueError("replay needs one nonempty panel")
    rows = []
    for record in frame.to_dict("records"):
        positions = dict.fromkeys(TIERS, 0)

        def generate(*, tier, prompt, temperature):
            assert prompt == record["question_id"] and temperature == TEMPERATURE
            position = positions[tier]
            positions[tier] += 1
            return record["tape"][tier][position], {
                "latency_s": {"local": 1.0, "flash": 2.0, "pro": 4.0}[tier],
                "cost_usd": None,
            }

        result = run_self_consistency_cascade(generate, record["question_id"],
                                             **asdict(policy), temperature=TEMPERATURE)
        diagnostic = analyze_self_consistency_trace(result, **asdict(policy))
        rows.append({"data_kind": "synthetic", "panel": record["panel"],
                     "question_id": record["question_id"], "group_id": record["group_id"],
                     "policy_id": policy.policy_id, **asdict(policy),
                     "correct": result["answer"] == record["gold"],
                     "accepted_by_consensus": diagnostic["acceptance_reason"] == "consensus",
                     "calls": result["calls_count"], "serial_latency_s": result["latency_s"],
                     "final_tier": result["final_tier"], "review_status": "not_reviewed"})
    return pd.DataFrame(rows)


def summarize(outcomes):
    rows = []
    for (panel, policy_id, k, min_votes), group in outcomes.groupby(
            ["panel", "policy_id", "k", "min_votes"], sort=False):
        rows.append({"data_kind": "synthetic", "panel": panel, "policy_id": policy_id,
                     "k": k, "min_votes": min_votes, "n_questions": len(group),
                     "n_groups": group.group_id.nunique(), "n_correct": int(group.correct.sum()),
                     "accuracy": float(group.correct.mean()),
                     "n_consensus_accepted": int(group.accepted_by_consensus.sum()),
                     "acceptance_coverage": float(group.accepted_by_consensus.mean()),
                     "calls_total": int(group.calls.sum()), "calls_per_question": float(group.calls.mean()),
                     "serial_latency_mean_s": float(group.serial_latency_s.mean())})
    return pd.DataFrame(rows)


def select_policy(selection_summary):
    """Selection-only boundary: reject any confirmation metrics, even mixed in."""
    if selection_summary.empty or set(selection_summary.panel) != {"selection"}:
        raise ValueError("policy selection only accepts selection-panel summaries")
    ranks = {p.policy_id: i for i, p in enumerate(CANDIDATES)}
    if set(selection_summary.policy_id) != set(ranks) or len(selection_summary) != len(ranks):
        raise ValueError("exactly the predeclared candidate set required")
    ordered = selection_summary.assign(rank=selection_summary.policy_id.map(ranks)).sort_values(
        ["accuracy", "calls_total", "rank"], ascending=[False, True, True])
    return CANDIDATES[int(ordered.iloc[0]["rank"])]


def run_example(frame=None):
    frame = fixture() if frame is None else frame.copy(deep=True)
    validate_panels(frame)
    selection = frame.loc[frame.panel == "selection"]
    selection_outcomes = pd.concat([replay_panel(selection, p) for p in CANDIDATES], ignore_index=True)
    selection_summary = summarize(selection_outcomes)
    selected = select_policy(selection_summary)
    # Lock BEFORE accessing/replaying any confirmation response or correctness.
    lock = {"selected": asdict(selected), "selected_policy_id": selected.policy_id,
            "baseline": asdict(BASELINE), "candidates": [asdict(p) for p in CANDIDATES],
            "tie_break": TIE_BREAK, "selection_sha256": fixture_hash(selection)}
    lock_sha = hashlib.sha256(json.dumps(lock, sort_keys=True).encode()).hexdigest()
    confirmation = frame.loc[frame.panel == "confirmation"]
    # Only two precommitted policies, NOT a second sweep / re-selection.
    replay_policies = tuple(dict.fromkeys((BASELINE, selected)))
    confirmation_outcomes = pd.concat([replay_panel(confirmation, p) for p in replay_policies],
                                      ignore_index=True)
    table = pd.concat([selection_summary, summarize(confirmation_outcomes)], ignore_index=True)
    table["selected_on_selection"] = table.policy_id == selected.policy_id
    table["fixed_baseline"] = table.policy_id == BASELINE.policy_id
    scores = table.loc[table.selected_on_selection].set_index("panel").accuracy
    comparison = pd.DataFrame([
        {"data_kind": "synthetic", "reporting_method": "NAIVE: search and report same panel",
         "policy_id": selected.policy_id, "evaluation_panel": "selection",
         "accuracy": float(scores["selection"]), "n_questions": len(selection)},
        {"data_kind": "synthetic", "reporting_method": "LOCKED: independent confirmation replay",
         "policy_id": selected.policy_id, "evaluation_panel": "confirmation",
         "accuracy": float(scores["confirmation"]), "n_questions": len(confirmation)},
    ])
    return {"seed": SEED if frame.equals(fixture()) else None, "data_kind": "synthetic",
            "fixture_sha256": fixture_hash(frame), "lock": lock, "lock_sha256": lock_sha,
            "summary": table, "comparison": comparison,
            "observed_gap": float(scores["selection"] - scores["confirmation"]),
            "outcomes": pd.concat([selection_outcomes, confirmation_outcomes], ignore_index=True)}


def plot_comparison(result):
    import matplotlib.pyplot as plt

    table = result["comparison"]
    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(range(len(table)), table.accuracy, color=["tab:orange", "tab:blue"])
    ax.set_xticks(range(len(table)), [f"{r.evaluation_panel}\nn={r.n_questions} question groups"
                                     for r in table.itertuples()])
    ax.set(title=f"Synthetic policy selection witness: {result['lock']['selected_policy_id']}",
           xlabel="Evaluation panel (same frozen policy; independent synthetic groups)",
           ylabel="Final accuracy (correct / all panel questions)", ylim=(0, 1.08))
    ax.bar_label(bars, labels=[f"{v:.1%}" for v in table.accuracy], padding=3)
    ax.legend(bars, ["Naive in-selection report", "Locked confirmation replay"], loc="lower right")
    fig.tight_layout()
    return fig


if __name__ == "__main__":
    output = run_example()
    print("SYNTHETIC ONLY; seed", output["seed"], "fixture_sha256", output["fixture_sha256"])
    print("lock", json.dumps(output["lock"], sort_keys=True))
    print(output["summary"].to_string(index=False))
    print("Observed selection-minus-confirmation gap:", output["observed_gap"])
