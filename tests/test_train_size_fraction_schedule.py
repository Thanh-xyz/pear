"""AP527: synthetic offline fraction schedules, without model APIs."""
from collections import UserDict
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

from eval.ablation import run_train_size_ablation


@pytest.fixture
def data():
    train = pd.DataFrame([
        {"id": f"t{i}-{j}", "group_id": f"g{i:02}",
         "question": f"train {i} {j}"}
        for i in range(20) for j in range(1 + i % 3)
    ])
    held = pd.DataFrame({"id": ["e"], "group_id": ["held"],
                         "question": ["evaluation"]})
    return train, held


@pytest.mark.parametrize("schedule", [
    list, lambda: iter(()), lambda: "", lambda: "1", lambda: b"",
    lambda: b"1", dict, lambda: {0.25: "ignored", 1.0: "ignored"},
    lambda: UserDict({0.5: "ignored"}), lambda: None, lambda: 0.5,
])
def test_invalid_schedule_rejected_before_all_callbacks(data, schedule):
    train, held = data
    before = [frame.copy(deep=True) for frame in data]
    fit = Mock(side_effect=AssertionError("unexpected fit"))
    factory = Mock(return_value=Mock(fit=fit))
    evaluator = Mock(side_effect=AssertionError("unexpected evaluator"))
    with pytest.raises(ValueError, match="[Ff]ractions"):
        run_train_size_ablation(train, held, factory, fractions=schedule(),
                                evaluator=evaluator)
    for spy in (factory, fit, evaluator):
        spy.assert_not_called()
    for actual, expected in zip(data, before):
        pd.testing.assert_frame_equal(actual, expected)


@pytest.mark.parametrize("invalid", [
    0, -0.1, 1.01, float("nan"), float("inf"), -float("inf"),
    True, np.bool_(False), "0.5", None, [0.5], 1j,
])
def test_invalid_final_generator_ratio_rejected_before_all_callbacks(data, invalid):
    before = [frame.copy(deep=True) for frame in data]
    consumed = []

    def schedule():
        for value in (0.1, 0.5, invalid):
            consumed.append(value)
            yield value

    fit = Mock(side_effect=AssertionError("unexpected fit"))
    factory = Mock(return_value=Mock(fit=fit))
    evaluator = Mock(side_effect=AssertionError("unexpected evaluator"))
    with pytest.raises(ValueError):
        run_train_size_ablation(*data, factory, fractions=schedule(), evaluator=evaluator)
    assert len(consumed) == 3
    for spy in (factory, fit, evaluator):
        spy.assert_not_called()
    for actual, expected in zip(data, before):
        pd.testing.assert_frame_equal(actual, expected)


def capture(data, **kwargs):
    fitted = []

    class Router:
        def fit(self, subset):
            self.train = subset.copy(deep=True)
            fitted.append(self.train)

    def evaluate(router, held):
        pd.testing.assert_frame_equal(held, data[1])
        return {"synthetic_score": float(sum(router.train.index)), "unknown_metric": None}

    result = run_train_size_ablation(*data, Router, seed=42, evaluator=evaluate, **kwargs)
    return result, fitted


@pytest.mark.parametrize("values", [
    [0.1, 0.25, 0.5, 1.0], [1.0, 0.25, 0.25, 0.1], [1.0],
])
def test_generator_matches_list_and_is_fully_consumed_before_first_fit(data, values):
    consumed = []

    def schedule():
        for value in values:
            consumed.append(value)
            yield value

    expected, expected_fits = capture(data, fractions=values)
    generator = schedule()

    class Once:
        calls = 0

        def __iter__(self):
            self.calls += 1
            assert self.calls == 1
            return generator

    once = Once()
    fitted = []

    class Router:
        def fit(self, subset):
            assert consumed == values  # Entire schedule preflight precedes fit.
            self.train = subset
            fitted.append(subset.copy(deep=True))

    def evaluate(router, held):
        return {"synthetic_score": float(sum(router.train.index)), "unknown_metric": None}

    actual = run_train_size_ablation(*data, Router, fractions=once, seed=42,
                                     evaluator=evaluate)
    assert once.calls == 1
    assert list(generator) == []
    assert actual.fraction.tolist() == values
    pd.testing.assert_frame_equal(actual, expected)
    for actual_fit, expected_fit in zip(fitted, expected_fits):
        pd.testing.assert_frame_equal(actual_fit, expected_fit)
    assert len(fitted) == len(values)


def test_default_schedule_unchanged(data):
    actual, fitted = capture(data)
    expected, expected_fits = capture(data, fractions=[0.1, 0.25, 0.5, 1.0])
    pd.testing.assert_frame_equal(actual, expected)
    assert actual.n_train_groups.tolist() == [2, 5, 10, 20]
    for actual_fit, expected_fit in zip(fitted, expected_fits):
        pd.testing.assert_frame_equal(actual_fit, expected_fit)
