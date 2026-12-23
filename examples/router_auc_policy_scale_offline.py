"""Synthetic ranking versus score-scale policy; no fitting, inference or selection."""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from eval.simulate import simulate_router
from src.labeling import TIERS
from src.routers.base import Router

SEED = 508  # Fixed hand-authored fixture; no random generator is consumed.
THRESHOLD = 0.6
AUC_ATOL = 1e-14
SCORES = ((.60, .23, .86), (.55, .72, .41), (.35, .59, .92),
          (.18, .29, .38), (.81, .47, .63), (.69, .83, .54),
          (.44, .66, .77), (.91, .91, .19))
CORRECT = ((True, False, True), (False, True, False), (False, False, True),
           (False, False, True), (True, False, True), (False, True, False),
           (False, True, True), (True, True, False))
TRANSFORMS = {"identity": lambda x: np.asarray(x),
              "square": lambda x: np.asarray(x) ** 2,
              "sqrt": lambda x: np.sqrt(x),
              "affine": lambda x: .1 + .8 * np.asarray(x)}


def fixture_spec():
    return {"seed": SEED, "scores": SCORES, "correct": CORRECT,
            "threshold": THRESHOLD, "tiers": list(TIERS),
            "transforms": ["x", "x**2", "sqrt(x)", "0.1+0.8*x"],
            "cost_usd_by_tier": [.001, .01, .1], "synthetic": True}


def fixture_hash():
    return hashlib.sha256(json.dumps(fixture_spec(), sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()


def fixture_rows():
    rows = []
    for i, correct in enumerate(CORRECT):
        row = {"id": f"scale-{i:02}", "question": f"synthetic question {i}",
               "source": "synthetic_ap508", "split": "train"}
        for j, tier in enumerate(TIERS):
            row.update({f"correct_{tier}": correct[j],
                        f"cost_usd_{tier}": [.001, .01, .1][j],
                        f"latency_s_{tier}": None})
        rows.append(row)
    return pd.DataFrame(rows)


class FixtureRouter(Router):
    """Lookup-only scores; real base Router owns eligibility/fallback semantics."""

    def __init__(self, transform):
        self.transform = TRANSFORMS[transform]
        self.lookup = {f"synthetic question {i}": score for i, score in enumerate(SCORES)}

    def predict_proba(self, questions):
        return self.transform([self.lookup[q] for q in questions])


def run_experiment():
    rows = fixture_rows()
    questions = rows.question.tolist()
    y = np.asarray(CORRECT, dtype=bool)
    base_scores = np.asarray(SCORES)
    baseline = FixtureRouter("identity").route(questions, THRESHOLD)
    rankings, policies, witnesses = [], [], []
    for name, transform in TRANSFORMS.items():
        router = FixtureRouter(name)
        scores = router.predict_proba(questions)
        for j, tier in enumerate(TIERS):
            # Every tier has both outcomes and unique scores: no tie creation.
            assert len(np.unique(scores[:, j])) == len(rows)
            assert np.array_equal(np.argsort(scores[:, j]), np.argsort(base_scores[:, j]))
            rankings.append({"transform": name, "tier": tier, "n": len(rows),
                             "positive_n": int(y[:, j].sum()),
                             "auc": roc_auc_score(y[:, j], scores[:, j]),
                             "brier": float(np.mean((scores[:, j] - y[:, j]) ** 2))})
        for mode, threshold in (("fixed", THRESHOLD),
                                ("transported", float(transform(THRESHOLD)))):
            summary, detail = simulate_router(router, rows, [threshold], measure_overhead=False)
            policy = summary.iloc[0].to_dict()
            changed = detail.tier_index.to_numpy() != np.asarray(baseline)
            policy.update(transform=name, mode=mode, changed_ids=int(changed.sum()),
                          synthetic=True)
            policies.append(policy)
            for i, record in enumerate(detail.to_dict("records")):
                record.update(transform=name, mode=mode, baseline_tier=baseline[i],
                              changed=bool(changed[i]), review_status="not_reviewed",
                              eligible_count=int((scores[i] >= threshold).sum()),
                              **{f"score_{tier}": float(scores[i, j])
                                 for j, tier in enumerate(TIERS)})
                witnesses.append(record)
    return {"seed": SEED, "fixture_sha256": fixture_hash(),
            "ranking": pd.DataFrame(rankings), "policy": pd.DataFrame(policies),
            "witnesses": pd.DataFrame(witnesses)}


def filter_witnesses(frame, *, transform=None, mode=None, id=None):
    selected = frame.copy(deep=True)
    for field, value in (("transform", transform), ("mode", mode), ("id", id)):
        if value is not None:
            selected = selected.loc[selected[field].eq(value)].copy()
    return selected


def main():
    result = run_experiment()
    print("synthetic_only; no fitting; cost is invented selected-tier USD, not a bill")
    print("seed", result["seed"], "fixture_sha256", result["fixture_sha256"])
    print(result["ranking"].to_string(index=False))
    print(result["policy"][["transform", "mode", "threshold", "scope_rows", "accuracy",
                             "cost_usd", "changed_ids"]].to_string(index=False))


if __name__ == "__main__":
    main()
