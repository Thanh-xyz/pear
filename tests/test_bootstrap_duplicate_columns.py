"""Offline ingestion guards: reject duplicate labels before lossy conversion."""
from copy import deepcopy
from unittest.mock import Mock

import pandas as pd
import pytest

from eval import benchmark_paired, cache_group_uncertainty


def cache_rows():
    return [
        dict(id="a1", group_id="a", theta=.95, hit=True,
             is_paraphrase=True, entry_correct=True, extra="one"),
        dict(id="a2", group_id="a", theta=.95, hit=False,
             is_paraphrase=False, entry_correct=None, extra="two"),
        dict(id="b1", group_id="b", theta=.95, hit=True,
             is_paraphrase=False, entry_correct=False, extra="three"),
    ]


def paired_rows():
    return [dict(id=str(i), group=g, correct=bool(i % 2), cost_usd=float(i),
                 answer_text="answer", error=None, extra="note")
            for i, g in enumerate(("a", "a", "b"))]


def duplicate_frame(rows, column, identical):
    frame = pd.DataFrame(rows)
    other = frame[[column]].copy()
    if not identical:
        other[column] = "conflicting duplicate"
    return pd.concat([frame, other], axis=1)


def guard_spies(monkeypatch, frame, module, constructor):
    conversion = Mock(side_effect=AssertionError("invalid frame converted"))
    sampling = Mock(side_effect=AssertionError("bootstrap started"))
    monkeypatch.setattr(frame, "to_dict", conversion)
    monkeypatch.setattr(module, constructor, sampling)
    return conversion, sampling


@pytest.mark.parametrize("column", list(cache_rows()[0]))
@pytest.mark.parametrize("identical", [False, True])
def test_cache_duplicate_columns_rejected_before_conversion_and_sampling(monkeypatch, column, identical):
    frame = duplicate_frame(cache_rows(), column, identical)
    before = frame.copy(deep=True)
    conversion, sampling = guard_spies(
        monkeypatch, frame, cache_group_uncertainty.random, "Random")
    with pytest.raises(ValueError, match="DataFrame columns must be unique.*duplicate"):
        cache_group_uncertainty.bootstrap_cache_groups(frame, theta=.95, n_bootstrap=11)
    conversion.assert_not_called()
    sampling.assert_not_called()
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("column", list(paired_rows()[0]))
@pytest.mark.parametrize("identical", [False, True])
@pytest.mark.parametrize("side", ["left", "right"])
def test_paired_duplicate_columns_rejected_before_conversion_and_sampling(monkeypatch, column, identical, side):
    rows = paired_rows()
    frame = duplicate_frame(rows, column, identical)
    before = frame.copy(deep=True)
    conversion, sampling = guard_spies(
        monkeypatch, frame, benchmark_paired.np.random, "default_rng")
    left, right = (frame, rows) if side == "left" else (rows, frame)
    with pytest.raises(ValueError, match="DataFrame columns must be unique.*duplicate"):
        benchmark_paired.compare_paired_benchmarks(left, right, n_bootstrap=11)
    conversion.assert_not_called()
    sampling.assert_not_called()
    pd.testing.assert_frame_equal(frame, before)


@pytest.mark.parametrize("seed", [0, 17, 42])
def test_unique_cache_frame_matches_records_without_mutation(seed):
    rows = cache_rows()
    original = deepcopy(rows)
    frame = pd.DataFrame(rows)
    before = frame.copy(deep=True)
    kwargs = dict(theta=.95, n_bootstrap=23, seed=seed)
    assert cache_group_uncertainty.bootstrap_cache_groups(frame, **kwargs) == (
        cache_group_uncertainty.bootstrap_cache_groups(rows, **kwargs))
    pd.testing.assert_frame_equal(frame, before)
    assert rows == original


@pytest.mark.parametrize("seed", [0, 17, 42])
def test_unique_paired_frames_match_records_without_mutation(seed):
    left = paired_rows()
    right = [dict(row, correct=not row["correct"], cost_usd=row["cost_usd"] + .5)
             for row in left]
    original = deepcopy((left, right))
    lf, rf = pd.DataFrame(left), pd.DataFrame(right)
    lb, rb = lf.copy(deep=True), rf.copy(deep=True)
    kwargs = dict(n_bootstrap=23, seed=seed)
    expected = benchmark_paired.compare_paired_benchmarks(left, right, **kwargs)
    for l, r in ((lf, rf), (lf, right), (left, rf)):
        assert benchmark_paired.compare_paired_benchmarks(l, r, **kwargs) == expected
    pd.testing.assert_frame_equal(lf, lb)
    pd.testing.assert_frame_equal(rf, rb)
    assert (left, right) == original
