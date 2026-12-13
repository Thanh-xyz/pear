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
ALLOWED_MODES = ("binary", "multiclass")
ALLOWED_WORD_TOKENIZERS = (None, "pyvi")
MULTICLASS_LABELS = (0, 1, 2, 3)


def _pyvi_word_preprocess(text: str) -> str:
    """Segment Vietnamese compound words with pyvi before TF-IDF word n-grams."""
    try:
        from pyvi import ViTokenizer
    except ImportError as error:
        raise ImportError(
            "word_tokenizer='pyvi' requires the 'pyvi' package (and 'sklearn-crfsuite')"
        ) from error
    return ViTokenizer.tokenize(text).lower()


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


def _multiclass_targets_from_correctness(train_rows):
    local = _binary_targets(train_rows["correct_local"], "correct_local")
    flash = _binary_targets(train_rows["correct_flash"], "correct_flash")
    pro = _binary_targets(train_rows["correct_pro"], "correct_pro")
    labels = np.full(len(train_rows), 3, dtype=np.int8)
    labels[pro == 1] = 2
    labels[flash == 1] = 1
    labels[local == 1] = 0
    return labels


def _multiclass_targets_from_label(series):
    values = []
    for index, value in enumerate(series.tolist()):
        if pd.isna(value):
            raise ValueError(f"Missing multiclass label at row {index}")
        if (isinstance(value, Real) and not isinstance(value, (bool, np.bool_))
                and np.isfinite(value) and float(value).is_integer()
                and int(value) in MULTICLASS_LABELS):
            values.append(int(value))
        else:
            raise ValueError("Multiclass labels must be integers in {0, 1, 2, 3}")
    return np.asarray(values, dtype=np.int8)


class TfidfRouter(Router):
    """Word + character n-gram TF-IDF router with binary or multiclass logistic models.

    In ``mode="binary"`` (default), each tier's correctness probability is estimated
    independently from the shared question-text TF-IDF representation (word 1-2 grams
    + char_wb 2-5 grams). Scores are not normalized across tiers and need not increase
    with tier.

    In ``mode="multiclass"``, a single 4-class logistic model predicts the canonical
    routing label ``y in {0, 1, 2, 3}`` (0=local, 1=flash, 2=pro, 3=all wrong) and maps
    class probabilities to cumulative per-tier sufficiency probabilities
    ``[P(y=0), P(y<=1), P(y<=2)]``.
    """

    def __init__(
        self,
        C=1.0,
        class_weight=None,
        max_features=None,
        random_state=42,
        mode="binary",
        word_tokenizer=None,
    ):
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
        if not isinstance(mode, str) or mode not in ALLOWED_MODES:
            raise ValueError("mode must be 'binary' or 'multiclass'")
        if word_tokenizer not in ALLOWED_WORD_TOKENIZERS:
            raise ValueError("word_tokenizer must be None or 'pyvi'")

        self.C = float(C)
        self.class_weight = class_weight
        self.max_features = None if max_features is None else int(max_features)
        self.random_state = int(random_state)
        self.mode = mode
        self.word_tokenizer = word_tokenizer
        self.vectorizer_ = None
        self.estimators_ = None

    def _build_vectorizer(self):
        word_kwargs = {
            "analyzer": "word",
            "ngram_range": (1, 2),
            "max_features": self.max_features,
        }
        if self.word_tokenizer == "pyvi":
            word_kwargs["preprocessor"] = _pyvi_word_preprocess
        return FeatureUnion([
            (
                "word",
                TfidfVectorizer(**word_kwargs),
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
        if train_rows.empty:
            if self.mode == "binary":
                required = {"question", *TARGET_COLUMNS}
                missing = sorted(required - set(train_rows.columns))
                if missing:
                    raise ValueError("Missing training columns: " + ", ".join(missing))
            else:
                if "question" not in train_rows.columns:
                    raise ValueError("Missing training columns: question")
                has_correctness = set(TARGET_COLUMNS).issubset(train_rows.columns)
                if not has_correctness and "label" not in train_rows.columns:
                    raise ValueError(
                        "Missing training columns: provide 'label' or "
                        + ", ".join(TARGET_COLUMNS)
                    )
            raise ValueError("Cannot fit the router on an empty training set")

        if self.mode == "binary":
            required = {"question", *TARGET_COLUMNS}
            missing = sorted(required - set(train_rows.columns))
            if missing:
                raise ValueError("Missing training columns: " + ", ".join(missing))
        else:
            if "question" not in train_rows.columns:
                raise ValueError("Missing training columns: question")
            has_correctness = set(TARGET_COLUMNS).issubset(train_rows.columns)
            if not has_correctness and "label" not in train_rows.columns:
                raise ValueError(
                    "Missing training columns: provide 'label' or "
                    + ", ".join(TARGET_COLUMNS)
                )

        questions = _question_list(train_rows["question"].tolist())
        vectorizer = self._build_vectorizer()
        features = vectorizer.fit_transform(questions)

        if self.mode == "binary":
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
        else:
            if set(TARGET_COLUMNS).issubset(train_rows.columns):
                target = _multiclass_targets_from_correctness(train_rows)
            else:
                target = _multiclass_targets_from_label(train_rows["label"])
            unique_classes = np.unique(target)
            if unique_classes.size == 1:
                estimators = {"multiclass": int(unique_classes[0])}
            else:
                estimator = LogisticRegression(
                    C=self.C,
                    class_weight=self.class_weight,
                    max_iter=1000,
                    random_state=self.random_state,
                )
                estimator.fit(features, target)
                estimators = {"multiclass": estimator}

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
        mode = getattr(self, "mode", "binary")
        if mode == "binary":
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

        estimator = self.estimators_["multiclass"]
        n_rows = len(questions)
        class_probs = np.zeros((n_rows, len(MULTICLASS_LABELS)), dtype=float)
        if isinstance(estimator, Integral):
            cls_int = int(estimator)
            if 0 <= cls_int < len(MULTICLASS_LABELS):
                class_probs[:, cls_int] = 1.0
        else:
            probabilities = estimator.predict_proba(features)
            for col_idx, cls_label in enumerate(estimator.classes_):
                cls_int = int(cls_label)
                if 0 <= cls_int < len(MULTICLASS_LABELS):
                    class_probs[:, cls_int] = probabilities[:, col_idx]

        p_local = class_probs[:, 0]
        p_flash = class_probs[:, 0] + class_probs[:, 1]
        p_pro = class_probs[:, 0] + class_probs[:, 1] + class_probs[:, 2]
        return np.clip(np.column_stack([p_local, p_flash, p_pro]), 0.0, 1.0).astype(
            float, copy=False
        )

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
        if not hasattr(loaded, "mode"):
            loaded.mode = "binary"
        if not hasattr(loaded, "word_tokenizer"):
            loaded.word_tokenizer = None
        return loaded
