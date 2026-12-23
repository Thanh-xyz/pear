"""AP476: synthetic contract witness using production inference and dispatch."""
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import socket
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.routers.base import Router
from src.routers.phobert import PhoBERTRouter

SEED = 476  # no sampling; recorded for reproducibility
ILLUSTRATIVE_THRESHOLD = 0.8  # demonstration only, not a fitted/production setting
FIXTURES = (
    ("synthetic-all-high", (3.0, 3.0, 3.0)),
    ("synthetic-all-low", (-3.0, -3.0, -3.0)),
    ("synthetic-flash-high", (-3.0, 3.0, 3.0)),
)
TIERS = ("local", "Flash", "Pro")
SOURCE_PATHS = ("src/routers/phobert.py", "src/routers/base.py",
                "notebooks/phobert_independent_scores_view.py")


def source_hashes():
    """Identify the local implementation used by this synthetic witness."""
    root = Path(__file__).resolve().parents[1]
    return {p: hashlib.sha256((root / p).read_bytes()).hexdigest()
            for p in SOURCE_PATHS}


@contextmanager
def offline_only():
    """Fail closed on socket network attempts; restore even after exceptions."""
    def forbidden(*args, **kwargs):
        raise AssertionError("Network forbidden in synthetic offline demonstration")
    with patch.object(socket.socket, "connect", forbidden), \
         patch.object(socket.socket, "connect_ex", forbidden), \
         patch.object(socket.socket, "sendto", forbidden), \
         patch.object(socket, "create_connection", forbidden), \
         patch.object(socket, "getaddrinfo", forbidden):
        yield


class _ScoreReplay(Router):
    """Replay scores only; dispatch remains Router.route, never copied here."""
    def __init__(self, scores):
        self.scores = scores

    def predict_proba(self, questions):
        return np.asarray([self.scores[q] for q in questions], dtype=float)


def run_demo():
    before = source_hashes()
    ids = [key for key, _ in FIXTURES]
    lookup = dict(FIXTURES)
    calls = []

    def logits_fn(questions):
        calls.append(list(questions))
        return np.asarray([lookup[q] for q in questions], dtype=float)

    with offline_only():
        router = PhoBERTRouter(logits_fn=logits_fn, word_segment=False,
                               device="cpu", batch_size=2, temperature=1.0)
        scores = router.predict_proba(ids)
        production = router.route(ids, ILLUSTRATIVE_THRESHOLD)
        positive = _ScoreReplay(dict(zip(ids, scores.copy()))).route(ids, ILLUSTRATIVE_THRESHOLD)
        # Intentionally WRONG multi-class interpretation of logits: negative control.
        logits = np.asarray([lookup[key] for key in ids])
        exp = np.exp(logits - logits.max(axis=1, keepdims=True))
        wrong_scores = exp / exp.sum(axis=1, keepdims=True)
        wrong_routes = _ScoreReplay(dict(zip(ids, wrong_scores))).route(ids, ILLUSTRATIVE_THRESHOLD)
    # Independent scalar oracle, not production _sigmoid or a reimplementation of routing.
    oracle = np.array([[1 / (1 + math.exp(-z)) for z in lookup[key]] for key in ids])
    np.testing.assert_allclose(scores, oracle, rtol=1e-14, atol=1e-15)
    assert production == positive
    assert production != wrong_routes
    rows = []
    for i, key in enumerate(ids):
        row = {"id": key, "source": "synthetic", "review_status": "not_reviewed"}
        for j, tier in enumerate(TIERS):
            row[f"logit_{tier}"] = float(logits[i, j])
            row[f"score_{tier}"] = float(scores[i, j])
            row[f"wrong_softmax_{tier}"] = float(wrong_scores[i, j])
        row.update(score_sum=float(scores[i].sum()),
                   production_tier=TIERS[production[i]],
                   positive_control_tier=TIERS[positive[i]],
                   wrong_softmax_tier=TIERS[wrong_routes[i]],
                   decision_changed=production[i] != wrong_routes[i])
        rows.append(row)
    if source_hashes() != before:
        raise RuntimeError("Source changed during synthetic witness; rerun on stable files")
    spec = {"fixtures": FIXTURES, "seed": SEED, "threshold": ILLUSTRATIVE_THRESHOLD,
            "temperature": 1.0, "word_segment": False, "batch_size": 2}
    metadata = {
        "seed": SEED, "n_synthetic_ids": len(ids), "review_status": "not_reviewed",
        "illustrative_threshold": ILLUSTRATIVE_THRESHOLD,
        "fixture_sha256": hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest(),
        "source_sha256": before,
        "positive_control_matches": f"{sum(a == b for a, b in zip(production, positive))}/{len(ids)}",
        "wrong_softmax_decision_changes": f"{sum(a != b for a, b in zip(production, wrong_routes))}/{len(ids)}",
        "max_abs_oracle_error": float(np.max(np.abs(scores - oracle))),
        "logits_fn_batches": calls,
        "checkpoint_cpu_latency_ms": "unknown",
        "r2_r3_comparison": "unknown",
    }
    return {"rows": pd.DataFrame(rows), "metadata": metadata}


def select_rows(rows, *, id=None):
    return rows.copy() if id is None else rows.loc[rows.id == id].copy()


def plot_scores(rows):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(11, 5), layout="constrained")
    x = np.arange(len(rows))
    for j, tier in enumerate(TIERS):
        ax.bar(x + (j - 1) * .24, rows[f"score_{tier}"], width=.24, label=tier)
    ax.axhline(ILLUSTRATIVE_THRESHOLD, color="black", linestyle="--", label="illustrative threshold = 0.8")
    ax.set(xticks=x, xticklabels=rows.id, ylim=(0, 1.08),
           xlabel="Synthetic ID (n=3 selected fixtures; not_reviewed)",
           ylabel="Independent correctness score (probability, unitless)",
           title="Production PhoBERTRouter + deterministic fake logits; NOT checkpoint accuracy")
    ax.legend(loc="upper right", bbox_to_anchor=(1, .8))
    return fig
