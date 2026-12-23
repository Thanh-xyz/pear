"""AP299: exact pair decomposition on fixed synthetic scores; no fitting/API."""
from __future__ import annotations

import hashlib
import json
import math
from numbers import Real

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":"))


def make_fixture():
    """Locked in advance: constant source scores, opposite 9:1 prevalences."""
    return pd.DataFrame([
        {"id": f"{source}-{i:02}", "source": source,
         "target": int(i < positives), "score": score}
        for source, positives, score in (("high", 9, .9), ("low", 1, .1))
        for i in range(10)
    ])


def _counts(positive_scores, negative_scores):
    # Intentionally quadratic: small audit fixtures, not a production estimator.
    concordant = discordant = ties = 0
    for positive in positive_scores:
        for negative in negative_scores:
            concordant += int(positive > negative)
            discordant += int(positive < negative)
            ties += int(positive == negative)
    return dict(concordant=concordant, discordant=discordant, ties=ties,
                pairs=concordant + discordant + ties)


def _finish(counts, total_pairs):
    pairs = counts["pairs"]
    credit = counts["concordant"] + .5 * counts["ties"]
    return dict(counts, credit=credit, auc=credit / pairs if pairs else None,
                weight=pairs / total_pairs if total_pairs else None)


def analyze_auc(frame):
    """Binary target=1 ranked above target=0; larger finite score is positive.

    Reject missing/invalid observations rather than silently changing coverage.
    Macro weights eligible sources equally; pair decomposition weights pairs.
    Single-class source AUC is None even if it participates in cross-source pairs.
    """
    frame = pd.DataFrame(frame).copy(deep=True)
    required = {"id", "source", "target", "score"}
    if not frame.columns.is_unique or not required.issubset(frame) or frame.empty:
        raise ValueError("Expected nonempty frame with unique id/source/target/score columns")
    for column in ("id", "source"):
        if not frame[column].map(lambda v: isinstance(v, str) and bool(v.strip())).all():
            raise ValueError(f"Expected nonempty string {column}")
    if frame.id.duplicated().any():
        raise ValueError("IDs must be unique")
    if not frame.target.map(lambda v: isinstance(v, Real) and not isinstance(
            v, (bool, np.bool_)) and math.isfinite(v) and v in (0, 1)).all():
        raise ValueError("target must be numeric binary 0/1")
    if not frame.score.map(lambda v: isinstance(v, Real) and not isinstance(
            v, (bool, np.bool_)) and math.isfinite(v)).all():
        raise ValueError("score must be finite numeric")
    frame["target"] = frame.target.astype(int)
    frame["score"] = frame.score.astype(float)
    frame = frame.sort_values("id").reset_index(drop=True)
    sources = sorted(frame.source.unique())
    positives = {s: frame.loc[(frame.source == s) & (frame.target == 1), "score"].tolist()
                 for s in sources}
    negatives = {s: frame.loc[(frame.source == s) & (frame.target == 0), "score"].tolist()
                 for s in sources}
    total_pairs = sum(map(len, positives.values())) * sum(map(len, negatives.values()))
    blocks = []
    aggregate = {name: dict(concordant=0, discordant=0, ties=0, pairs=0)
                 for name in ("within", "between")}
    for positive_source in sources:
        for negative_source in sources:
            counts = _counts(positives[positive_source], negatives[negative_source])
            kind = "within" if positive_source == negative_source else "between"
            for key, value in counts.items():
                aggregate[kind][key] += value
            blocks.append(dict(positive_source=positive_source,
                               negative_source=negative_source, kind=kind,
                               **_finish(counts, total_pairs)))
    per_source = []
    for source in sources:
        subset = frame.loc[frame.source == source]
        defined = bool(positives[source] and negatives[source])
        per_source.append(dict(source=source, rows=len(subset),
                               positives=len(positives[source]), negatives=len(negatives[source]),
                               auc=float(roc_auc_score(subset.target, subset.score)) if defined else None,
                               reason=None if defined else "single_class_source"))
    components = {name: _finish(counts, total_pairs) for name, counts in aggregate.items()}
    eligible = [row["auc"] for row in per_source if row["auc"] is not None]
    pooled = float(roc_auc_score(frame.target, frame.score)) if total_pairs else None
    reconstructed = sum(c["credit"] for c in components.values()) / total_pairs if total_pairs else None
    if pooled is not None and not math.isclose(pooled, reconstructed, abs_tol=1e-12):
        raise AssertionError("Pair decomposition disagrees with sklearn ROC AUC")
    return dict(rows=len(frame), sources=len(sources), eligible_sources=len(eligible),
                source_coverage=len(eligible) / len(sources),
                eligible_rows=sum(row["rows"] for row in per_source if row["auc"] is not None),
                total_pairs=total_pairs, per_source=per_source, pair_blocks=blocks,
                components=components, pooled_auc=pooled,
                pooled_auc_reason=None if total_pairs else "single_class_overall",
                macro_source_auc=sum(eligible) / len(eligible) if eligible else None,
                reconstructed_pooled_auc=reconstructed,
                fixture_sha256=hashlib.sha256(canonical_json(
                    frame[["id", "source", "target", "score"]].to_dict("records")).encode()).hexdigest())


def run_example():
    baseline = make_fixture()
    shifted = baseline.copy(deep=True)
    shifted.loc[shifted.source == "high", "score"] -= 1.0
    return dict(task_id="AP299", scope="synthetic_only_not_heldout", fit_calls=0,
                auc_evaluator="sklearn.metrics.roc_auc_score (same as loso_learned_offline)",
                baseline=analyze_auc(baseline), source_shifted=analyze_auc(shifted))


if __name__ == "__main__":
    print(canonical_json(run_example()))
