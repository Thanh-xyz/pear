"""Offline sampling-unit demonstration; never an estimate of model quality.

Run with ``.venv/bin/python -m examples.self_consistency_cluster_units_offline``.
The deliberately wrong bootstrap repeats the FINAL question outcome per terminal
vote, not individual vote correctness: its point estimand stays question accuracy
only because every question has the same three terminal votes.
"""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd

from eval.self_consistency_diagnostics import analyze_self_consistency_trace
from src.routers.cascade import run_self_consistency_cascade

SEED = 504
N_BOOT = 6000


def fixture():
    """Gold and synthetic outcome schedule frozen before production routing."""
    rng = np.random.default_rng(SEED)
    outcomes = rng.permutation([True] * 16 + [False] * 8)
    return pd.DataFrame([
        {"question_id": f"q{i:02}", "group_id": f"independent-q{i:02}",
         "gold": str(100 + i), "scheduled_correct": bool(ok),
         "escalate": i % 3 == 0, "review_status": "not_reviewed"}
        for i, ok in enumerate(outcomes)
    ])


def fixture_hash(frame):
    payload = json.dumps(frame.to_dict("records"), sort_keys=True,
                         separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def collect_fixture(frame):
    """Use real cascade and diagnostics with synthetic IO; no policy copies."""
    questions, votes = [], []
    for record in frame.to_dict("records"):
        positions = {}
        final_answer = record["gold"] if record["scheduled_correct"] else "9999"

        def generate(*, tier, prompt, temperature):
            position = positions.get(tier, 0)
            positions[tier] = position + 1
            answer = (str(8000 + position) if tier == "local" and record["escalate"]
                      else final_answer)
            return answer, {"latency_s": 1.0 if tier == "local" else 2.0,
                            "cost_usd": None}

        result = run_self_consistency_cascade(
            generate, record["question_id"], k=3, min_votes=2, temperature=0.7)
        diagnostic = analyze_self_consistency_trace(result, k=3, min_votes=2)
        correct = result["answer"] == record["gold"]
        questions.append({**record, "final_answer": result["answer"],
                          "final_correct": correct, "final_tier": result["final_tier"],
                          "calls": result["calls_count"],
                          "serial_latency_s": diagnostic["latency_s"]})
        for position, step in enumerate(result["trace"]):
            votes.append({"question_id": record["question_id"],
                          "group_id": record["group_id"], "vote_index": position,
                          "tier": step["tier"], "response": step["response"],
                          "terminal_vote": step["tier"] == result["final_tier"],
                          "final_correct": correct})
    return pd.DataFrame(questions), pd.DataFrame(votes)


def bootstrap_units(votes, *, seed=SEED, n_boot=N_BOOT):
    """Compare pseudo-independent terminal votes with independent questions.

    Percentile 95% intervals assume iid question groups from a hypothetical
    question population. One question per group is required by this fixture.
    These intervals are descriptive synthetic diagnostics, not coverage proofs.
    """
    if votes.empty or n_boot < 1:
        raise ValueError("nonempty votes and positive n_boot required")
    groups = votes.groupby("group_id", sort=True)
    if (groups.question_id.nunique() != 1).any() or (groups.final_correct.nunique() != 1).any():
        raise ValueError("each group must have one question and final outcome")
    if (votes.groupby("question_id").group_id.nunique() != 1).any():
        raise ValueError("question cannot span independent groups")
    questions = groups.final_correct.first().astype(float)
    terminal = votes.loc[votes.terminal_vote]
    counts = terminal.groupby("group_id").size()
    if set(counts.index) != set(questions.index) or counts.nunique() != 1:
        raise ValueError("equal nonzero terminal vote counts required for common estimand")
    rows = []
    for method, values in (
        ("WRONG: iid terminal vote rows", terminal.final_correct.to_numpy(dtype=float)),
        ("Question-group bootstrap", questions.to_numpy()),
    ):
        rng = np.random.default_rng(seed)
        samples = rng.choice(values, size=(n_boot, len(values)), replace=True).mean(axis=1)
        lo, hi = np.quantile(samples, [.025, .975])
        rows.append({"method": method, "accuracy": float(questions.mean()),
                     "ci_low": lo, "ci_high": hi, "width": hi - lo,
                     "resampled_units": len(values), "n_questions": len(questions),
                     "n_independent_groups": len(questions), "n_vote_rows": len(votes),
                     "n_terminal_rows": len(terminal), "n_boot": n_boot,
                     "estimand": "equal-question final cascade accuracy"})
    return pd.DataFrame(rows)


def run_example():
    frame = fixture()
    questions, votes = collect_fixture(frame)
    duplicated = pd.concat([votes, votes], ignore_index=True)
    base = bootstrap_units(votes).assign(control="Original logs")
    doubled = bootstrap_units(duplicated).assign(control="Duplicated logs (not new calls)")
    return {"seed": SEED, "fixture_sha256": fixture_hash(frame),
            "questions": questions, "votes": votes,
            "intervals": pd.concat([base, doubled], ignore_index=True)}


def plot_intervals(intervals):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 4.8))
    for index, row in intervals.reset_index(drop=True).iterrows():
        wrong = row["method"].startswith("WRONG")
        ax.hlines(index, row.ci_low, row.ci_high, color="tab:red" if wrong else "tab:blue",
                  linewidth=3, label=("Wrong iid votes" if wrong else "Question groups")
                  if index < 2 else None)
        ax.plot(row.accuracy, index, "ko")
    ax.set_yticks(range(len(intervals)),
                  [f"{r.control}\n{r.method}; n={r.resampled_units} sampled units"
                   for r in intervals.itertuples()])
    ax.set_xlim(0, 1)
    ax.set_xlabel("Final accuracy (fraction correct / 24 synthetic questions); 95% percentile interval")
    ax.set_ylabel("Logging control / bootstrap unit")
    ax.set_title("Repeated votes are not additional independent questions")
    ax.legend(loc="lower left")
    fig.tight_layout()
    return fig


if __name__ == "__main__":
    output = run_example()
    print("seed", output["seed"], "fixture_sha256", output["fixture_sha256"])
    print(output["intervals"].to_string(index=False))
