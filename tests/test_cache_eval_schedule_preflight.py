"""Offline evaluator schedule contracts (synthetic data; no model calls)."""
from fractions import Fraction
from unittest.mock import Mock

import numpy as np
import pytest

import eval.cache_eval as module


@pytest.fixture
def pairs():
    return [dict(base_question="base 1", query_question="query 1",
                 is_paraphrase=True, base_embedding=[1, 0], query_embedding=[1, 0]),
            dict(base_question="base 1", query_question="query 2",
                 is_paraphrase=False, base_embedding=[1, 0], query_embedding=[1, 0])]


class NoTruth:
    def __bool__(self):
        raise AssertionError("custom truthiness must never be called")

    def __float__(self):
        raise AssertionError("custom float coercion must never be called")


@pytest.fixture
def cache_spy(monkeypatch):
    spy = Mock()
    monkeypatch.setattr(module, "SemanticCache", spy)
    return spy


def assert_no_cache(spy):
    spy.assert_not_called()
    spy.return_value.get.assert_not_called()
    spy.return_value.put.assert_not_called()


@pytest.mark.parametrize("bad", [True, False, np.bool_(True), "0.9", None,
                                  complex(0.5), NoTruth(), np.nan, np.inf,
                                  -np.inf, -0.01, 1.01, 10**400, [0.5]])
@pytest.mark.parametrize("generator", [False, True])
def test_late_bad_threshold_prevents_all_cache_activity(pairs, cache_spy, bad, generator):
    schedule = [0.5, bad]
    if generator:
        schedule = (value for value in schedule)
    with pytest.raises(ValueError, match=r"thresholds\[1\].*finite real"):
        module.evaluate_cache_thresholds(pairs, thresholds=schedule)
    assert_no_cache(cache_spy)


@pytest.mark.parametrize("bad", [0, 1, "false", "true", None, [], {},
                                  np.bool_(True), NoTruth(), np.nan])
@pytest.mark.parametrize("generator", [False, True])
def test_late_bad_number_guard_prevents_all_cache_activity(pairs, cache_spy, bad, generator):
    schedule = [True, bad]
    if generator:
        schedule = (value for value in schedule)
    with pytest.raises(ValueError, match=r"require_same_numbers_options\[1\].*bool"):
        module.evaluate_cache_thresholds(
            pairs, thresholds=(x for x in [0.5, 1]),
            require_same_numbers_options=schedule,
        )
    assert_no_cache(cache_spy)


@pytest.mark.parametrize("field", ["thresholds", "require_same_numbers_options"])
@pytest.mark.parametrize("factory", [lambda: [], lambda: (), lambda: iter(()),
                                      lambda: "", lambda: "01", lambda: b"01",
                                      lambda: bytearray(b"01"), lambda: {0: True},
                                      lambda: {}, lambda: None, lambda: 1])
def test_invalid_schedule_containers(pairs, cache_spy, field, factory):
    with pytest.raises(ValueError, match=field):
        module.evaluate_cache_thresholds(pairs, **{field: factory()})
    assert_no_cache(cache_spy)


class OnceIterable:
    def __init__(self, values):
        self.values = values
        self.iterations = 0

    def __iter__(self):
        self.iterations += 1
        assert self.iterations == 1, "schedule iterated more than once"
        return iter(self.values)

    def __bool__(self):
        raise AssertionError("schedule truthiness must never be called")


@pytest.mark.parametrize("container", [lambda x: (v for v in x), OnceIterable,
                                       np.asarray, tuple])
def test_cartesian_order_duplicates_and_list_equivalence(pairs, container):
    thresholds = [0, 1, 0.5, 0.5]
    guards = [False, True, False]
    expected = module.evaluate_cache_thresholds(
        pairs, thresholds=thresholds, require_same_numbers_options=guards)
    # numpy bool scalars are intentionally not accepted as Python bools.
    guard_container = OnceIterable if container is np.asarray else container
    actual = module.evaluate_cache_thresholds(
        pairs, thresholds=container(thresholds),
        require_same_numbers_options=guard_container(guards))
    assert len(actual) == 12
    assert [(r["require_same_numbers"], r["theta"]) for r in actual] == [
        (guard, theta) for guard in guards for theta in thresholds]
    # Wall-clock latency is not deterministic; all metric formulas must agree.
    without_latency = lambda rows: [
        {k: v for k, v in row.items() if "latency" not in k} for row in rows]
    assert without_latency(actual) == without_latency(expected)


def test_real_numeric_types_and_boundaries_are_accepted(pairs):
    values = [0, 1, np.float32(0.5), np.float64(0.75), np.int64(1), Fraction(1, 4)]
    rows = module.evaluate_cache_thresholds(
        pairs, thresholds=iter(values), require_same_numbers_options=iter([True]))
    assert [row["theta"] for row in rows] == [float(value) for value in values]


@pytest.mark.parametrize("field", ["thresholds", "require_same_numbers_options"])
def test_late_iterator_failure_still_precedes_cache(pairs, cache_spy, field):
    def broken():
        yield True if field == "require_same_numbers_options" else 0.5
        raise ValueError("synthetic schedule failure")

    with pytest.raises(ValueError, match="synthetic schedule failure"):
        module.evaluate_cache_thresholds(pairs, **{field: broken()})
    assert_no_cache(cache_spy)
