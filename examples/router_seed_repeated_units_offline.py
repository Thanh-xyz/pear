"""AP523: repeated seed × evaluation-ID accounting; synthetic, no fitting/network."""
from __future__ import annotations

import hashlib
import json
from numbers import Integral

import pandas as pd

from eval.error_analysis import classify_route_error, summarize_route_errors

SEEDS = (11, 23, 37)
LABELS = (0, 1, 2, 1, 2, 0)
PREDICTIONS = ((0, 0, 2, 1, 2, 1), (0, 1, 1, 1, 2, 0), (0, 1, 2, 0, 1, 0))
CORRECTNESS = ((True, False, True, True, True, False),
               (True, True, False, True, True, True),
               (True, True, True, False, False, True))


def make_fixture():
    """Locked observations, not a claim about the result of any real fit."""
    return pd.DataFrame([
        {"seed": seed, "id": f"q{i:02d}", "group_id": f"g{i // 2}",
         "label": label, "predicted_tier": PREDICTIONS[s][i],
         "answer_correct": CORRECTNESS[s][i], "source": "synthetic",
         "review_status": "not_reviewed"}
        for s, seed in enumerate(SEEDS) for i, label in enumerate(LABELS)
    ])


def analyze(rows):
    """Require a complete, balanced, solvable panel; reject instead of dropping rows.

    This narrow example does not silently treat missing outcomes/label3 as errors.
    Use a separate configuration panel per call (keys are seed, id).
    """
    frame = pd.DataFrame(rows).copy(deep=True)
    required = {"seed", "id", "group_id", "label", "predicted_tier", "answer_correct"}
    if frame.empty or not required.issubset(frame.columns):
        raise ValueError("Require a nonempty complete panel with required columns")
    for col in ("id", "group_id"):
        if not frame[col].map(lambda x: isinstance(x, str) and bool(x.strip())).all():
            raise ValueError(f"Invalid {col}")
    if not frame.seed.map(lambda x: isinstance(x, Integral) and not isinstance(x, bool) and x >= 0).all():
        raise ValueError("Invalid seed")
    if frame.duplicated(["seed", "id"]).any():
        raise ValueError("Duplicate key (seed, id); no silent deduplication")
    for col in ("label", "predicted_tier"):
        if not frame[col].map(lambda x: isinstance(x, Integral) and not isinstance(x, bool) and x in (0, 1, 2)).all():
            raise ValueError("Only fully observed solvable labels/tiers 0,1,2 supported")
    if not frame.answer_correct.map(lambda x: isinstance(x, bool)).all():
        raise ValueError("answer_correct must be observed boolean")
    if frame.groupby("id")[["group_id", "label"]].nunique().ne(1).any().any():
        raise ValueError("Evaluation group/label must remain fixed across seeds")
    if frame.groupby("seed").id.nunique().ne(frame.id.nunique()).any():
        raise ValueError("Every seed must contain exactly the same evaluation IDs")
    frame = frame.sort_values(["seed", "id"]).reset_index(drop=True)
    records = frame.to_dict("records")
    frame["route"] = [classify_route_error(r["predicted_tier"], r["label"]) for r in records]
    frame["under"] = frame.route.eq("under_route")
    frame["over"] = frame.route.eq("over_route")
    frame["route_error"] = frame.under | frame.over
    frame["answer_error"] = ~frame.answer_correct
    per_seed = []
    for seed, part in frame.groupby("seed", sort=True):
        shared = summarize_route_errors(part.to_dict("records"))["overall"]
        per_seed.append({"seed": int(seed), "n_questions": len(part),
                         "n_under_route": shared["under_route"],
                         "n_over_route": shared["over_route"],
                         "under_route_rate": shared["under_route_rate"],
                         "over_route_rate": shared["over_route_rate"],
                         "route_error_rate": float(part.route_error.mean()),
                         "answer_error_rate": float(part.answer_error.mean())})
    questions = frame.groupby(["id", "group_id"], sort=True).agg(
        n_seeds=("seed", "nunique"), ever_under_route=("under", "any"),
        ever_over_route=("over", "any"), ever_route_error=("route_error", "any"),
        ever_answer_error=("answer_error", "any")).reset_index()
    questions["review_status"] = "not_reviewed"
    summary = {"n_unique_questions": int(frame.id.nunique()),
               "n_unique_groups": int(frame.group_id.nunique()),
               "n_seeds": int(frame.seed.nunique()), "n_prediction_rows": len(frame)}
    seed_table = pd.DataFrame(per_seed)
    for name in ("under_route", "over_route", "route_error", "answer_error"):
        summary[f"mean_{name}_rate_across_seeds"] = float(seed_table[f"{name}_rate"].mean())
        summary[f"n_questions_ever_{name}"] = int(questions[f"ever_{name}"].sum())
        summary[f"fraction_questions_ever_{name}"] = float(questions[f"ever_{name}"].mean())
    canonical = json.dumps(records, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {"synthetic_only": True, "fixture_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
            "summary": summary, "per_seed": per_seed, "per_question": questions.to_dict("records")}


def estimand_table(result):
    s = result["summary"]
    return pd.DataFrame([
        {"estimand": "Mean routing error across seeds", "rate_fraction": s["mean_route_error_rate_across_seeds"],
         "numerator": "mean of per-seed routing error fractions",
         "denominator": f"{s['n_unique_questions']} questions per seed; {s['n_seeds']} equal-weight seeds"},
        {"estimand": "Question ever under-routed", "rate_fraction": s["fraction_questions_ever_under_route"],
         "numerator": str(s["n_questions_ever_under_route"]),
         "denominator": f"{s['n_unique_questions']} unique questions"},
    ])


def run_example():
    return analyze(make_fixture())


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2, allow_nan=False))
