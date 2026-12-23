"""Exact IID wrong-identity contrast; no clients, sampling, or policy changes.

Run from repository root: .venv/bin/python -m examples.self_consistency_wrong_answer_diversity_offline
"""
from collections import Counter
from fractions import Fraction
from itertools import product
import hashlib
import json
import math

import pandas as pd

from src.routers.cascade import majority_consensus

K = 3
MIN_VOTES = 2
GOLD = "42"
TOLERANCE = 1e-12
OUTCOMES = ("accepted_correct", "accepted_wrong", "escalated")


def fixture():
    """IID categorical probabilities; gold fixed independently of consensus."""
    return {"concentrated": {GOLD: Fraction(3, 5), "10": Fraction(2, 5)},
            "dispersed": {GOLD: Fraction(3, 5), "10": Fraction(1, 5),
                          "20": Fraction(1, 5)}}


def enumerate_condition(probabilities, *, gold=GOLD):
    """Return every ordered triple with its exact product probability.

    The count-based witness only checks helper parity on these collision-free
    numeric labels; actual decisions always come from majority_consensus.
    """
    if gold not in probabilities or sum(probabilities.values()) != 1:
        raise ValueError("gold must be present and probabilities must sum to one")
    if any(not isinstance(p, Fraction) or p <= 0 for p in probabilities.values()):
        raise ValueError("use positive exact Fraction probabilities")
    labels = list(probabilities)
    if any(majority_consensus([s] * K, min_votes=MIN_VOTES) != s for s in labels):
        raise ValueError("labels must already be normalized and nonempty")
    if any(majority_consensus([a, b], min_votes=2) is not None
           for a, b in product(labels, repeat=2) if a != b):
        raise ValueError("normalized labels must not collide")
    rows = []
    for votes in product(labels, repeat=K):
        weight = math.prod(probabilities[v] for v in votes)
        counts = Counter(votes)
        witness = next((v for v, n in counts.items() if n >= MIN_VOTES), None)
        answer = majority_consensus(list(votes), min_votes=MIN_VOTES)
        assert answer == witness, (votes, answer, witness)
        outcome = ("escalated" if answer is None else
                   "accepted_correct" if answer == gold else "accepted_wrong")
        rows.append({"votes": votes, "weight": weight, "answer": answer,
                     "outcome": outcome, "review_status": "not_reviewed"})
    assert sum(r["weight"] for r in rows) == 1
    return rows


def run_example():
    conditions = fixture()
    manifest = {"k": K, "min_votes": MIN_VOTES, "gold": GOLD,
                "seed": None, "method": "exhaustive IID product; no RNG",
                "probabilities": {c: {a: str(p) for a, p in probs.items()}
                                  for c, probs in conditions.items()}}
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    spaces, summaries = {}, []
    for condition, probs in conditions.items():
        rows = enumerate_condition(probs)
        spaces[condition] = rows
        summary = {"condition": condition, "ordered_triples": len(rows),
                   "per_vote_correct": str(probs[GOLD])}
        masses = {o: sum((r["weight"] for r in rows if r["outcome"] == o), Fraction())
                  for o in OUTCOMES}
        assert sum(masses.values()) == 1
        summary.update({o: float(m) for o, m in masses.items()})
        summary["exact"] = {o: str(m) for o, m in masses.items()}
        summaries.append(summary)
    return {"data_kind": "synthetic", "manifest": manifest, "fixture_sha256": digest,
            "tolerance": TOLERANCE, "summaries": summaries, "spaces": spaces}


def summary_frame(result):
    return pd.DataFrame([{k: v for k, v in r.items() if k != "exact"}
                         for r in result["summaries"]])


def space_frame(result):
    """Full finite space, not a sample or an unweighted frequency table."""
    return pd.DataFrame([{"condition": condition, **row,
                          "weight": str(row["weight"]),
                          "probability": float(row["weight"])}
                         for condition, rows in result["spaces"].items() for row in rows])


def plot_probabilities(result):
    import matplotlib.pyplot as plt

    ax = summary_frame(result).set_index("condition")[list(OUTCOMES)].plot.bar(
        stacked=True, figsize=(9, 5), rot=0)
    ax.set(title="Synthetic IID votes: wrong-answer identity only (k=3, min_votes=2)",
           xlabel="Wrong-answer distribution (P(correct per vote)=0.6)",
           ylabel="Probability per independent three-vote trial", ylim=(0, 1))
    ax.legend(title="Local decision", loc="upper left", bbox_to_anchor=(1.01, 1))
    ax.figure.tight_layout()
    return ax.figure


if __name__ == "__main__":
    print(json.dumps(run_example(), default=str, indent=2))
