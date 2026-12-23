"""AP315: fixed-score, class-prior shift diagnostic; no fit or selection."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

# Locked before metric calculation, illustrative only, not a project threshold.
THRESHOLD = 0.5
VARIANTS = ("embedding_only", "embedding_manual")
PREVALENCES = (0.2, 0.5, 0.8)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def make_fixture():
    """Two hypothetical feature-variant score columns, not learned predictions."""
    return pd.DataFrame({
        "id": [f"synthetic-{i:02}" for i in range(8)],
        "target": [1, 1, 1, 1, 0, 0, 0, 0],
        "embedding_only": [0.9, 0.7, 0.6, 0.4, 0.8, 0.55, 0.3, 0.1],
        "embedding_manual": [0.95, 0.8, 0.4, 0.3, 0.7, 0.6, 0.2, 0.1],
    })


def validate(frame):
    required = {"id", "target", *VARIANTS}
    if (frame.empty or not frame.columns.is_unique
            or not required.issubset(frame.columns)):
        raise ValueError("Expected nonempty fixture with unique required columns")
    if (not frame.id.map(lambda x: isinstance(x, str) and bool(x.strip())).all()
            or frame.id.duplicated().any()):
        raise ValueError("IDs must be unique nonempty strings")
    for column in ("target", *VARIANTS):
        if (not pd.api.types.is_numeric_dtype(frame[column])
                or pd.api.types.is_bool_dtype(frame[column])
                or not np.isfinite(frame[column].to_numpy(dtype=float)).all()):
            raise ValueError(f"{column} must be finite numeric")
    if not frame.target.isin([0, 1]).all():
        raise ValueError("target must be binary 0/1")


def class_weights(frame, prevalence):
    """Total mass stays n; each class's conditional empirical law is unchanged."""
    validate(frame)
    if (isinstance(prevalence, bool) or not np.isfinite(prevalence)
            or not 0 <= prevalence <= 1):
        raise ValueError("prevalence must be finite in [0,1]")
    n = len(frame)
    counts = frame.target.value_counts()
    if 0 not in counts or 1 not in counts:
        raise ValueError("Reweighting requires both original classes; cannot invent scores")
    return np.where(frame.target.eq(1), n * prevalence / counts[1],
                    n * (1 - prevalence) / counts[0])


def analyze(frame, weights=None):
    """Report weighted confusion and metrics; undefined ratios are null + reason."""
    frame = frame.copy(deep=True)
    validate(frame)
    w = np.ones(len(frame)) if weights is None else np.asarray(weights, dtype=float)
    if (w.shape != (len(frame),) or not np.isfinite(w).all()
            or (w < 0).any() or w.sum() <= 0):
        raise ValueError("weights must be finite, nonnegative, aligned, with positive mass")
    y = frame.target.to_numpy(dtype=int)
    positive, negative = float(w[y == 1].sum()), float(w[y == 0].sum())
    total = positive + negative
    prevalence = positive / total
    rows = []
    for variant in VARIANTS:
        scores = frame[variant].to_numpy(dtype=float)
        pred = scores >= THRESHOLD
        tp = float(w[(y == 1) & pred].sum())
        fp = float(w[(y == 0) & pred].sum())
        fn, tn = positive - tp, negative - fp
        tpr = tp / positive if positive else None
        fpr = fp / negative if negative else None
        # Independent Bayes reconstruction from conditional rates and class prior.
        denominator = (tpr * prevalence + fpr * (1 - prevalence)
                       if tpr is not None and fpr is not None else None)
        active = w > 0
        rows.append({
            "variant": variant, "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "roc_auc": float(roc_auc_score(y[active], scores[active], sample_weight=w[active]))
            if positive and negative else None,
            "roc_auc_reason": None if positive and negative else "single_effective_class",
            "average_precision": float(average_precision_score(
                y[active], scores[active], sample_weight=w[active])) if positive else None,
            "average_precision_reason": None if positive else "no_positive_mass",
            "accuracy": (tp + tn) / total,
            "precision": tp / (tp + fp) if tp + fp else None,
            "precision_reason": None if tp + fp else "no_predicted_positive_mass",
            "recall": tpr, "recall_reason": None if positive else "no_positive_mass",
            "fpr": fpr, "fpr_reason": None if negative else "no_negative_mass",
            "precision_from_rates": tpr * prevalence / denominator if denominator else None,
            "baseline_majority_accuracy": max(positive, negative) / total,
            "baseline_majority_class": 1 if positive > negative else 0,
        })
    return {
        "original_id_count": len(frame),
        "original_class_counts": {str(c): int((y == c).sum()) for c in (0, 1)},
        "effective_class_weights": {"0": negative, "1": positive},
        "effective_total_weight": total, "prevalence": prevalence,
        "threshold": THRESHOLD,
        "id_weights": [{"id": identity, "weight": float(weight)}
                       for identity, weight in zip(frame.id, w, strict=True)],
        "metrics": rows,
    }


def run_example():
    frame = make_fixture()
    return {
        "task_id": "AP315", "scope": "synthetic_only_not_test_results",
        "fixture_sha256": digest(frame.to_dict("records")),
        "threshold": THRESHOLD, "variants": list(VARIANTS),
        "fit_calls": 0, "winner_selected": False,
        "api_usage": None, "cost_usd": None,
        "average_precision_is_apgr": False,
        "scenarios": [analyze(frame, class_weights(frame, p)) for p in PREVALENCES],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    result = run_example()
    text = canonical(result) + "\n"
    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "results.json").write_text(text, encoding="utf-8")
        make_fixture().to_csv(args.output_dir / "fixture.csv", index=False)
    print(text, end="")


if __name__ == "__main__":
    main()
