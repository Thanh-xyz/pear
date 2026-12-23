"""Synthetic numerical diagnostic, not checkpoint AUC or a routing change."""
from __future__ import annotations

import hashlib
import json
from itertools import combinations

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from src.routers.phobert import _sigmoid


TIERS = ("local", "flash", "pro")
LABELS = {"local": (0, 0, 1, 1), "flash": (1, 1, 0, 0), "pro": (0, 1, 1, 0)}
SCENARIOS = {"moderate_control": (-2.0, -1.0, 1.0, 2.0),
             "positive_saturation": (40.0, 41.0, 42.0, 43.0)}


def make_fixture():
    """Literal three independent correctness heads, not routing class labels."""
    rows = []
    for scenario, logits in SCENARIOS.items():
        probabilities = _sigmoid(np.asarray(logits, dtype=np.float64))
        for tier in TIERS:
            for i, (logit, probability, label) in enumerate(
                zip(logits, probabilities, LABELS[tier])
            ):
                rows.append(dict(question_id=f"synthetic-{scenario}-{i:02d}",
                                 scenario=scenario, tier=tier, synthetic=True,
                                 correctness=label, logit=logit,
                                 probability=float(probability)))
    return pd.DataFrame(rows)


def pair_counts(labels, scores):
    """Small-fixture AUC: P(positive > negative) + 0.5 P(tie).

    Count all unordered tied pairs separately: same-label ties do not enter AUC.
    This deliberately quadratic implementation is for this tiny diagnostic only.
    """
    labels, scores = np.asarray(labels), np.asarray(scores, dtype=float)
    if (labels.ndim != 1 or scores.shape != labels.shape or not len(labels)
            or not np.isin(labels, [0, 1]).all() or not np.isfinite(scores).all()):
        raise ValueError("Expected aligned finite scores and binary labels")
    positive, negative = scores[labels == 1], scores[labels == 0]
    if not len(positive) or not len(negative):
        raise ValueError("AUC requires both correctness classes")
    differences = positive[:, None] - negative[None, :]
    concordant = int((differences > 0).sum())
    discordant = int((differences < 0).sum())
    tied = int((differences == 0).sum())
    n_pairs = int(differences.size)
    return dict(concordant=concordant, discordant=discordant,
                tied_cross_label=tied, n_cross_label_pairs=n_pairs,
                tied_all_pairs=sum(a == b for a, b in combinations(scores, 2)),
                auc_pairwise=(concordant + 0.5 * tied) / n_pairs)


def run_diagnostic():
    fixture = make_fixture()
    records = []
    for (scenario, tier), group in fixture.groupby(["scenario", "tier"], sort=False):
        for score in ("logit", "probability"):
            counts = pair_counts(group.correctness, group[score])
            library_auc = float(roc_auc_score(group.correctness, group[score]))
            if not np.isclose(library_auc, counts["auc_pairwise"], rtol=0, atol=1e-15):
                raise AssertionError("Pairwise and sklearn AUC disagree")
            records.append(dict(scenario=scenario, tier=tier, score=score,
                                n_questions=len(group), **counts,
                                auc_sklearn=library_auc))
    canonical = fixture.to_json(orient="records", double_precision=15)
    manifest = dict(task_id="AP546", synthetic_only=True, model_inference_measured=False,
                    review_status="not_reviewed", seed=None,
                    generation="literal fixture; no randomness", dtype=str(fixture.logit.dtype),
                    temperature=1.0, n_questions=fixture.question_id.nunique(),
                    n_question_tier_rows=len(fixture),
                    fixture_sha256=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
                    hash_encoding="pandas records JSON, fixed row order, double_precision=15")
    return manifest, fixture, pd.DataFrame(records)


def main():
    manifest, fixture, summary = run_diagnostic()
    print(json.dumps(manifest, indent=2, allow_nan=False))
    with pd.option_context("display.precision", 17):
        print("\nSYNTHETIC question-tier scores\n" + fixture.to_string(index=False))
        print("\nPair counts and per-output AUC\n" + summary.to_string(index=False))


if __name__ == "__main__":
    main()
