"""AP538: exact utility first, actual modeled price second, index last."""
from itertools import permutations

import numpy as np
import pytest

from src.routers.base import Router
from src.routers.threshold import CostAwareThresholdRouter


class FixedRouter(Router):
    def __init__(self, scores):
        self.scores = scores

    def predict_proba(self, questions):
        return np.tile(self.scores, (len(questions), 1))


@pytest.mark.parametrize("costs", list(permutations((0.0, 0.5, 1.0))))
@pytest.mark.parametrize("lam", [0.0, 0.5, 2.0])
def test_exact_ties_choose_cheapest_actual_price(costs, lam):
    # Binary fractions keep all constructed utilities exactly equal.
    scores = np.asarray(costs) * (lam / 4) + 0.125
    router = CostAwareThresholdRouter(FixedRouter(scores), costs)
    # Normalize the penalty so that every utility is exactly 0.125.
    assert router.route_with_lambda(["synthetic"], lam / 4) == [costs.index(0.0)]


@pytest.mark.parametrize("costs, expected", [
    ((1.0, 0.0, 0.0), 1),
    ((0.0, 1.0, 0.0), 0),
    ((1.0, 1.0, 1.0), 0),
    ((0.0, 0.0, 0.0), 0),
])
def test_equal_prices_use_lowest_index(costs, expected):
    router = CostAwareThresholdRouter(FixedRouter([0.5] * 3), costs)
    assert router.route(["synthetic"], 0) == [expected]


def test_near_tie_does_not_override_exact_utility_maximum():
    router = CostAwareThresholdRouter(
        FixedRouter([0.5, 0.5 + 2**-45, 0.1]), (0.0, 1.0, 0.0))
    assert router.route(["synthetic"], 0) == [1]


def test_cheapest_nonmaximal_tier_is_ineligible():
    router = CostAwareThresholdRouter(FixedRouter([0.1, 0.5, 0.5]), (0, 2, 1))
    assert router.route(["synthetic"], 0) == [2]


def test_empty_questions():
    router = CostAwareThresholdRouter(FixedRouter([0.5] * 3), (2, 1, 0))
    assert router.route([], 0) == []
