"""TF-IDF + LogisticRegression router for independent per-tier correctness scores."""
from __future__ import annotations

import math
from numbers import Integral, Real
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion

from src.routers.base import Router

TIERS = ("local", "flash", "pro")
TARGET_COLUMNS = tuple("correct_" + tier for tier in TIERS)


def _question_list(questions):
    if isinstance(questions, (str, bytes)):
        raise ValueError("Questions must be a sequence of nonempty strings")
    try:
        values = list(questions)
    except TypeError as error:
        raise ValueError("Questions must be a sequence of nonempty strings") from error
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("Questions must be a sequence of nonempty strings")
    return values


def _binary_targets(series, column):
    values = []
    for index, value in enumerate(series.tolist()):
        if pd.isna(value):
            raise ValueError(f"Missing correctness target in {column} at row {index}")
        if isinstance(value, (bool, np.bool_)):
            values.append(int(value))
        elif (isinstance(value, Real) and not isinstance(value, (bool, np.bool_))
              and np.isfinite(value) and value in (0, 1)):
            values.append(int(value))
        else:
            raise ValueError(f"Correctness targets in {column} must be boolean or 0/1")
    return np.asarray(values, dtype=np.int8)


class TfidfRouter(Router):
    """Word + character n-gram TF-IDF with three independent binary logistic models.

    Each tier's correctness probability is estimated independently from the shared
    question-text TF-IDF representation (word 1-2 grams + char_wb 2-5 grams).
    Scores are not normalized across tiers and need not increase with tier.
    """

    def __init__(self, C=1.0, class_weight=None, max_features=None, random_state=42):
        if (isinstance(C, (bool, np.bool_)) or not isinstance(C, Real)
                or not math.isfinite(C) or C <= 0):
            raise ValueError("C must be a positive finite number")
        if class_weight not in (None, "balanced"):
            raise ValueError("class_weight must be None or 'balanced'")
        if max_features is not None and (
            isinstance(max_features, (bool, np.bool_))
            or not isinstance(max_features, Integral)
            or max_features < 1
        ):
            raise ValueError("max_features must be None or a positive integer")
        if isinstance(random_state, (bool, np.bool_)) or not isinstance(random_state, Integral):
            raise ValueError("random_state must be an integer")

        self.C = float(C)
        self.class_weight = class_weight
        self.max_features = None if max_features is None else int(max_features)
        self.random_state = int(random_state)
        self.vectorizer_ = None
        self.estimators_ = None

    def _build_vectorizer(self):
        return FeatureUnion([
            (
                "word",
                TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 2),
                    max_features=self.max_features,
                ),
            ),
            (
                "char_wb",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(2, 5),
                    max_features=self.max_features,
                ),
            ),
        ])

    def fit(self, train_rows):
        if not isinstance(train_rows, pd.DataFrame):
            raise ValueError("train_rows must be a pandas DataFrame")
        required = {"question", *TARGET_COLUMNS}
        missing = sorted(required - set(train_rows.columns))
        if missing:
            raise ValueError("Missing training columns: " + ", ".join(missing))
        if train_rows.empty:
            raise ValueError("Cannot fit the router on an empty training set")

        questions = _question_list(train_rows["question"].tolist())
        vectorizer = self._build_vectorizer()
        features = vectorizer.fit_transform(questions)

        estimators = {}
        for tier, target_column in zip(TIERS, TARGET_COLUMNS):
            target = _binary_targets(train_rows[target_column], target_column)
            unique_classes = np.unique(target)
            if unique_classes.size == 1:
                estimators[tier] = float(unique_classes[0])
                continue
            estimator = LogisticRegression(
                C=self.C,
                class_weight=self.class_weight,
                max_iter=1000,
                random_state=self.random_state,
            )
            estimator.fit(features, target)
            estimators[tier] = estimator

        self.vectorizer_ = vectorizer
        self.estimators_ = estimators
        return self

    def predict_proba(self, questions):
        if self.estimators_ is None or self.vectorizer_ is None:
            raise RuntimeError("TfidfRouter must be fitted before prediction")
        questions = _question_list(questions)
        if not questions:
            return np.empty((0, len(TIERS)), dtype=float)

        features = self.vectorizer_.transform(questions)
        scores = []
        for tier in TIERS:
            estimator = self.estimators_[tier]
            if isinstance(estimator, float):
                scores.append(np.full(len(questions), estimator, dtype=float))
            else:
                probabilities = estimator.predict_proba(features)
                positive = np.flatnonzero(estimator.classes_ == 1)
                scores.append(
                    probabilities[:, positive[0]]
                    if positive.size
                    else np.zeros(len(questions), dtype=float)
                )
        return np.column_stack(scores).astype(float, copy=False)

    def save(self, path):
        if self.estimators_ is None or self.vectorizer_ is None:
            raise RuntimeError("TfidfRouter must be fitted before saving")
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, target)
        return target

    @classmethod
    def load(cls, path):
        loaded = joblib.load(Path(path))
        if not isinstance(loaded, cls):
            raise TypeError(f"Expected a {cls.__name__} artifact, got {type(loaded).__name__}")
        return loaded
