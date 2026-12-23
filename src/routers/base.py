"""Independent per-tier correctness probabilities and explicit dispatch rules."""
from __future__ import annotations

from abc import ABC, abstractmethod
import math
from numbers import Integral, Real

import numpy as np


def validate_threshold(threshold):
    # Check the interval before math.isfinite coerces an unbounded int to float.
    if (isinstance(threshold, (bool, np.bool_)) or not isinstance(threshold, Real)
            or not 0 <= threshold <= 1 or not math.isfinite(threshold)):
        raise ValueError("Routing threshold must be a finite number in [0,1]")
    return float(threshold)


def _questions(questions):
    if isinstance(questions, (str, bytes)):
        raise ValueError("Questions must be a sequence of nonempty strings")
    values = list(questions)
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("Questions must be a sequence of nonempty strings")
    return values


def _probabilities(values, rows):
    values = np.asarray(values, dtype=object)
    if values.shape != (rows, 3):
        raise ValueError("Correctness probabilities must have shape (n_questions,3)")
    if any(isinstance(value, (bool, np.bool_)) or not isinstance(value, Real)
           or not 0 <= value <= 1 or not math.isfinite(value) for value in values.flat):
        raise ValueError("Correctness probabilities must be finite numbers in [0,1]")
    return values.astype(float)


class Router(ABC):
    """The three scores are P(correct for that tier), not class probabilities.

    Scores need neither sum to one nor increase with model tier. Fitting is never
    performed by the simulator, and only question strings are passed to route.
    """

    def fit(self, train_rows):
        raise NotImplementedError("This router does not implement fitting")

    @abstractmethod
    def predict_proba(self, questions):
        """Return an (n,3) array of independent per-tier correctness scores."""

    def route(self, questions, threshold):
        questions = _questions(questions)
        threshold = validate_threshold(threshold)
        probabilities = _probabilities(self.predict_proba(questions), len(questions))
        eligible = probabilities >= threshold
        return [int(np.argmax(row)) if row.any() else 2 for row in eligible]


class ConstantRouter(Router):
    """A fixed-tier baseline, independent of threshold and question contents.

    A fixed dispatch policy has no learned estimate of correctness. Its
    predict_proba deliberately raises instead of exposing fake one-hot scores.
    """

    def __init__(self, tier):
        if isinstance(tier, (bool, np.bool_)) or not isinstance(tier, Integral) or tier not in (0, 1, 2):
            raise ValueError("Constant tier must be integer 0,1 or 2")
        self.tier = int(tier)

    def predict_proba(self, questions):
        raise NotImplementedError("A fixed-tier policy does not estimate correctness probabilities")

    def route(self, questions, threshold):
        questions = _questions(questions)
        validate_threshold(threshold)
        return [self.tier] * len(questions)
