"""Offline regression for the shared router's unit-interval boundary."""
import numpy as np
import pytest

from src.routers.base import ConstantRouter, Router, _probabilities, validate_threshold


HUGE = 10**10000
INVALID = [HUGE, -HUGE, True, np.bool_(False), float("nan"),
           float("inf"), float("-inf"), -0.1, 1.1, "0.5", None]
INVALID_IDS = ["huge", "negative-huge", "bool", "numpy-bool", "nan",
               "inf", "negative-inf", "negative", "above-one", "string", "none"]


class CountingRouter(Router):
    def __init__(self, scores=None):
        self.calls = 0
        self.scores = [[0.2, 0.8, 0.4]] if scores is None else scores

    def predict_proba(self, questions):
        self.calls += 1
        return self.scores


@pytest.mark.parametrize("value", INVALID, ids=INVALID_IDS)
def test_invalid_threshold_is_value_error_before_inference(value):
    router = CountingRouter()
    with pytest.raises(ValueError, match=r"threshold.*finite.*\[0,1\]"):
        validate_threshold(value)
    with pytest.raises(ValueError, match=r"threshold.*finite.*\[0,1\]"):
        router.route(["question"], value)
    assert router.calls == 0


@pytest.mark.parametrize("value", INVALID, ids=INVALID_IDS)
@pytest.mark.parametrize("tier", [0, 1, 2])
def test_constant_router_keeps_threshold_contract(value, tier):
    with pytest.raises(ValueError, match=r"threshold.*finite.*\[0,1\]"):
        ConstantRouter(tier).route(["question"], value)


@pytest.mark.parametrize("value", INVALID, ids=INVALID_IDS)
@pytest.mark.parametrize("column", [0, 1, 2])
def test_invalid_probability_is_value_error(value, column):
    scores = [[0.2, 0.8, 0.4]]
    scores[0][column] = value
    with pytest.raises(ValueError, match=r"probabilities.*finite.*\[0,1\]"):
        _probabilities(scores, 1)
    router = CountingRouter(scores)
    with pytest.raises(ValueError, match=r"probabilities.*finite.*\[0,1\]"):
        router.route(["question"], 0.5)
    assert router.calls == 1


@pytest.mark.parametrize("scores", [[], [0.2, 0.8, 0.4], [[0.2, 0.8]],
                                  [[0.2, 0.8, 0.4, 0.5]],
                                  [[0.2, 0.8, 0.4]] * 2,
                                  [[[0.2, 0.8, 0.4]]]])
def test_invalid_probability_shape(scores):
    with pytest.raises(ValueError, match="shape"):
        _probabilities(scores, 1)


@pytest.mark.parametrize("threshold,expected", [
    (0, [0, 0, 0]), (1, [0, 2, 2]),
    (np.int64(0), [0, 0, 0]), (np.int64(1), [0, 2, 2]),
    (np.float32(0.5), [0, 1, 2]), (np.float64(0.5), [0, 1, 2]),
])
def test_valid_numeric_scalars_and_independent_scores(threshold, expected):
    # Deliberately neither normalized nor monotonic across tiers.
    scores = [[np.int64(1), np.float32(0.8), np.float64(0.2)],
              [0, 0.8, 0.4], [0.1, 0.2, 0.3]]
    converted = validate_threshold(threshold)
    assert type(converted) is float
    probabilities = _probabilities(scores, 3)
    assert probabilities.dtype == np.dtype(float)
    np.testing.assert_allclose(probabilities, scores)
    router = CountingRouter(scores)
    assert router.route(["one", "two", "three"], threshold) == expected
    assert router.calls == 1
    for tier in range(3):
        assert ConstantRouter(tier).route(["one", "two"], threshold) == [tier, tier]


@pytest.mark.parametrize("threshold", [0, 1, np.float64(0.5)])
def test_empty_batch_preserves_shape_and_dispatch(threshold):
    scores = np.empty((0, 3))
    assert _probabilities(scores, 0).shape == (0, 3)
    router = CountingRouter(scores)
    assert router.route([], threshold) == []
    assert router.calls == 1
    for tier in range(3):
        assert ConstantRouter(tier).route([], threshold) == []
