"""Train-only depth-bounded trees for independent per-tier correctness scores."""
from __future__ import annotations

from numbers import Integral, Real

import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier

from src.features import FEATURE_COLUMNS, extract_question_features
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


class DecisionTreeRouter(Router):
    """Three separate depth-bounded trees, one per tier's correctness.

    Each tree estimates correctness independently from the shared fixed
    question-text features. Its leaf fraction is an uncalibrated score; scores
    are not normalized across tiers.
    """

    def __init__(self, max_depth=4, random_state=42):
        if (isinstance(max_depth, (bool, np.bool_)) or not isinstance(max_depth, Integral)
                or not 1 <= max_depth <= 4):
            raise ValueError("max_depth must be an integer from 1 through 4")
        if (isinstance(random_state, (bool, np.bool_)) or not isinstance(random_state, Integral)):
            raise ValueError("random_state must be an integer")
        self.max_depth = int(max_depth)
        self.random_state = int(random_state)
        self.estimators_ = None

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
        features = extract_question_features(questions).loc[:, FEATURE_COLUMNS]
        estimators = {}
        for tier, target_column in zip(TIERS, TARGET_COLUMNS):
            target = _binary_targets(train_rows[target_column], target_column)
            estimator = DecisionTreeClassifier(
                max_depth=self.max_depth,
                random_state=self.random_state,
                class_weight=None,
            )
            estimator.fit(features, target)
            estimators[tier] = estimator

        self.estimators_ = estimators
        self.feature_names_in_ = tuple(FEATURE_COLUMNS)
        return self

    def predict_proba(self, questions):
        if self.estimators_ is None:
            raise RuntimeError("DecisionTreeRouter must be fitted before prediction")
        questions = _question_list(questions)
        if not questions:
            return np.empty((0, len(TIERS)), dtype=float)
        features = extract_question_features(questions).loc[:, FEATURE_COLUMNS]
        scores = []
        for tier in TIERS:
            estimator = self.estimators_[tier]
            probabilities = estimator.predict_proba(features)
            positive = np.flatnonzero(estimator.classes_ == 1)
            scores.append(probabilities[:, positive[0]] if positive.size else np.zeros(len(questions)))
        return np.column_stack(scores).astype(float, copy=False)
