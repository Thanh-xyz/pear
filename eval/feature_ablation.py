"""Controlled offline feature ablation, without encoder loading or policy tuning.

Caller supplies a precomputed ID -> vector mapping and an evaluator with signature
``evaluator(fitted_head, X_eval, eval_frame) -> metrics``. The evaluator owns target
semantics: this module never infers unobserved cascade correctness. No evaluation
labels are needed to fit or transform. Inputs must already be deduplicated and
gold conflicts resolved upstream; group, ID and NFC/whitespace-normalized
question disjointness are checked here (not paraphrase detection).
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from numbers import Integral
from typing import Any
import unicodedata

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from src.features import FEATURE_COLUMNS, extract_question_features


@dataclass
class FeatureVariant:
    head: Any
    train_features: np.ndarray
    eval_features: np.ndarray
    feature_names: tuple[str, ...]
    diagnostic_only: bool


@dataclass
class FeatureAblationResult:
    metrics: pd.DataFrame
    variants: dict[str, FeatureVariant]
    manual_scaler: StandardScaler
    source_vocabulary: tuple[str, ...]
    seed: int


def _validate_column_contract(train_df, eval_df, **roles):
    """Keep label/identity/input roles distinct before any extraction or fit."""
    seen = {}
    for role, column in roles.items():
        if not isinstance(column, str) or not column.strip():
            raise ValueError(f"{role} must be a nonblank string column name")
        if column in seen:
            raise ValueError(
                f"Column role conflict: {seen[column]} and {role} "
                f"both name {column!r}; all column roles must be distinct"
            )
        seen[column] = role
    for context, frame in (("train", train_df), ("eval", eval_df)):
        duplicates = frame.columns[frame.columns.duplicated()].tolist()
        if duplicates:
            raise ValueError(f"{context} frame has duplicate column names: {duplicates!r}")


def _strings(frame, column):
    if column not in frame or frame.empty:
        raise ValueError(f"Expected nonempty frame with {column}")
    values = frame[column].tolist()
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError(f"{column} must contain nonempty strings")
    return values


def _embedding_rows(ids, embeddings):
    vectors = []
    for key in ids:
        if key not in embeddings:
            raise ValueError(f"Missing embedding for ID {key}")
        raw = np.asarray(embeddings[key])
        if (raw.ndim != 1 or raw.size == 0
                or raw.dtype.kind not in "iuf" or not np.isfinite(raw).all()):
            raise ValueError(f"Embedding for ID {key} must be a finite real 1D vector")
        # A finite wider dtype (e.g. longdouble) may overflow on conversion.
        # Reject it at ingestion, before any scaler/classifier fit or evaluation.
        with np.errstate(over="ignore"):
            vector = raw.astype(np.float64, copy=True)
        if not np.isfinite(vector).all():
            raise ValueError(f"Embedding for ID {key} must remain finite after float64 conversion")
        vectors.append(vector)
    if len({vector.shape for vector in vectors}) != 1:
        raise ValueError("Embedding shape mismatch")
    return np.stack(vectors)


def _reject_question_overlap(train_ids, train_questions, eval_ids, eval_questions):
    """Reject cross-frame equality after NFC and split/join whitespace only."""
    def key(question):
        return " ".join(unicodedata.normalize("NFC", question).split())

    train_by_content = {}
    for identity, question in zip(train_ids, train_questions):
        train_by_content.setdefault(key(question), identity)
    for identity, question in zip(eval_ids, eval_questions):
        train_identity = train_by_content.get(key(question))
        if train_identity is not None:
            raise ValueError(
                "Train/evaluation question content overlap (NFC + whitespace): "
                f"train ID {train_identity!r}; evaluation ID {identity!r}"
            )


def run_embedding_feature_ablation(
    train_df: pd.DataFrame,
    eval_df: pd.DataFrame,
    embeddings: Mapping[str, Any],
    *,
    target_col: str,
    evaluator: Callable[[Any, np.ndarray, pd.DataFrame], Mapping[str, Any]],
    head=None,
    seed: int = 42,
    id_col: str = "id",
    group_col: str = "group_id",
    question_col: str = "question",
    source_col: str = "source",
) -> FeatureAblationResult:
    """Compare embedding / +manual / +manual+source on exactly the supplied rows.

    All variants clone one sklearn-compatible classifier template, with every
    exposed random_state set to seed. Default is LogisticRegression(max_iter=1000).
    Embeddings are unmodified; only manual features are standardized. Source uses
    sorted train-only one-hot vocabulary, with unknown sources encoded all-zero.
    Targets are explicit string labels, never derived or coerced. Evaluator metrics
    cannot override variant identity or the mandatory source diagnostic flag.
    Returned matrices/scaler/vocabulary permit reproducibility audits, not a claim
    of predictive utility. No splitting, threshold search or held-out IO occurs.
    Cross-frame question equality after Unicode NFC and whitespace split/join is
    rejected before fitting; case, numbers, operators and accents are preserved.
    All five column roles require distinct nonblank string names (used literally).
    Duplicate column names in either frame, including unused columns, are rejected
    before extraction or fitting. The evaluation target column remains optional.
    Evaluator must be callable (TypeError otherwise), checked before extraction,
    cloning or fitting; its truth value is never inspected.
    Seed must be an Integral in [0, 2**32 - 1], excluding Python/NumPy bools
    (ValueError otherwise). It is normalized to Python int before any fitting
    and retained exactly in the result and per-variant metadata.
    Embeddings must be a Mapping from IDs to vectors (TypeError otherwise),
    checked before extraction, scaling or cloning; truthiness is never inspected.
    train_df and eval_df must be pandas DataFrames (subclasses accepted), with
    both types checked before accessing either frame's columns, empty or copy.
    Other containers raise TypeError naming the argument; no coercion is done.
    """
    for name, frame in (("train_df", train_df), ("eval_df", eval_df)):
        if not isinstance(frame, pd.DataFrame):
            raise TypeError(f"{name} must be a pandas DataFrame")
    if not isinstance(embeddings, Mapping):
        raise TypeError("embeddings must be a Mapping from IDs to vectors")
    if not callable(evaluator):
        raise TypeError("evaluator must be callable")
    if (isinstance(seed, (bool, np.bool_)) or not isinstance(seed, Integral)
            or not 0 <= seed <= 2**32 - 1):
        raise ValueError("seed must be an integer in [0, 2**32 - 1], excluding bool")
    seed = int(seed)
    _validate_column_contract(
        train_df, eval_df, id_col=id_col, group_col=group_col,
        question_col=question_col, source_col=source_col, target_col=target_col,
    )
    train, evaluation = train_df.copy(deep=True), eval_df.copy(deep=True)
    train_ids, eval_ids = _strings(train, id_col), _strings(evaluation, id_col)
    all_ids = train_ids + eval_ids
    if len(set(all_ids)) != len(all_ids):
        raise ValueError("Duplicate ID within or across train/evaluation")
    if set(_strings(train, group_col)) & set(_strings(evaluation, group_col)):
        raise ValueError("Train/evaluation group overlap")
    train_questions = _strings(train, question_col)
    eval_questions = _strings(evaluation, question_col)
    _reject_question_overlap(train_ids, train_questions, eval_ids, eval_questions)
    train_sources = _strings(train, source_col)
    eval_sources = _strings(evaluation, source_col)
    targets = np.asarray(_strings(train, target_col), dtype=object)
    if len(set(targets)) < 2:
        raise ValueError("Training requires at least two target classes")
    # Validate all vectors before constructing or fitting any classifier.
    matrix = _embedding_rows(all_ids, embeddings)
    train_embedding, eval_embedding = matrix[:len(train)], matrix[len(train):]
    scaler = StandardScaler()
    train_manual = scaler.fit_transform(extract_question_features(train_questions))
    eval_manual = scaler.transform(extract_question_features(eval_questions))
    vocabulary = tuple(sorted(set(train_sources)))

    def source_block(sources):
        return np.asarray([[float(source == known) for known in vocabulary]
                           for source in sources], dtype=float)

    template = clone(head if head is not None else LogisticRegression(max_iter=1000))
    template.set_params(**{key: seed for key in template.get_params(deep=True)
                           if key.split("__")[-1] == "random_state"})
    names = tuple(f"embedding_{i}" for i in range(matrix.shape[1]))
    manual_names = tuple(f"manual:{name}" for name in FEATURE_COLUMNS)
    source_names = tuple(f"source:{source}" for source in vocabulary)
    train_blocks = (train_embedding, train_manual, source_block(train_sources))
    eval_blocks = (eval_embedding, eval_manual, source_block(eval_sources))
    name_blocks = (names, manual_names, source_names)
    variants, records = {}, []
    for count, name in enumerate(("embedding_only", "embedding_manual",
                                  "embedding_manual_source"), start=1):
        X_train = np.concatenate(train_blocks[:count], axis=1)
        X_eval = np.concatenate(eval_blocks[:count], axis=1)
        classifier = clone(template)
        classifier.fit(X_train.copy(), targets.copy())
        metrics = dict(evaluator(classifier, X_eval.copy(), evaluation.copy(deep=True)))
        diagnostic = count == 3
        variants[name] = FeatureVariant(classifier, X_train, X_eval,
                                       sum(name_blocks[:count], ()), diagnostic)
        records.append({**metrics, "variant": name, "diagnostic_only": diagnostic,
                        "n_features": X_train.shape[1], "n_train": len(train),
                        "n_eval": len(evaluation), "seed": seed})
    return FeatureAblationResult(pd.DataFrame(records), variants, scaler, vocabulary, seed)
