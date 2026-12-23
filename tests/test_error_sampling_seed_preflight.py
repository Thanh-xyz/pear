"""Synthetic-only seed preflight and unchanged review sampling contracts."""
import copy

import numpy as np
import pytest

from eval import error_analysis


@pytest.mark.parametrize("seed", [
    None, True, False, np.bool_(True), np.bool_(False), 42.0, np.float64(42),
    float("nan"), float("inf"), "42", -1, np.int64(-1),
    np.random.default_rng(42), np.random.SeedSequence(42), [42],
])
def test_invalid_seed_precedes_iteration_classification_and_rng(seed, monkeypatch):
    events = []

    class SpyRows:
        def __iter__(self):
            events.append("iterate")
            raise AssertionError("invalid seed must not read rows")

    def forbidden(*args, **kwargs):
        events.append("classify_or_rng")
        raise AssertionError("invalid seed must fail preflight")

    monkeypatch.setattr(error_analysis, "classify_route_error", forbidden)
    monkeypatch.setattr(error_analysis.np.random, "default_rng", forbidden)
    with pytest.raises(ValueError, match="seed"):
        error_analysis.sample_error_cases(SpyRows(), seed=seed)
    assert events == []


def synthetic_rows():
    rows = [
        {"id": f"{pred}-{i:04}", "predicted_tier": pred, "label": label,
         "question": r"Tiếng Việt: $x^2 + \alpha$ ≠ 0", "source": "fixture",
         "review_status": "reviewed"}
        for pred, label, count in ((0, 2, 45), (2, 0, 35))
        for i in range(count)
    ]
    rows.extend({"id": f"excluded-{i}", "predicted_tier": pred, "label": label}
                for i, (pred, label) in enumerate([(1, 1), (0, 3), (None, 2)]))
    return rows


@pytest.mark.parametrize("seed", [0, 42, 2**32 + 7, 2**64 - 1])
def test_numpy_integer_matches_python_integer(seed):
    rows = synthetic_rows()
    expected = error_analysis.sample_error_cases(rows, seed=seed)
    assert error_analysis.sample_error_cases(rows, seed=np.uint64(seed)) == expected
    if seed <= np.iinfo(np.int64).max:
        assert error_analysis.sample_error_cases(rows, seed=np.int64(seed)) == expected


@pytest.mark.parametrize("seed", [42, np.int64(42), np.uint64(2**64 - 1), 2**256 + 123])
def test_rng_receives_python_int_without_seed_truncation(seed, monkeypatch):
    original = np.random.default_rng
    received = []

    def spy(value):
        received.append(value)
        assert type(value) is int
        return original(value)

    monkeypatch.setattr(error_analysis.np.random, "default_rng", spy)
    error_analysis.sample_error_cases(synthetic_rows(), seed=seed)
    assert received == [int(seed)]


@pytest.mark.parametrize("seed", [0, 42, 2**256 + 123])
def test_legacy_draw_order_counts_status_and_input_preserved(seed):
    rows = synthetic_rows()
    before = copy.deepcopy(rows)
    rng = np.random.default_rng(seed)
    expected = {}
    for route, pred, size in (("under_route", 0, 30), ("over_route", 2, 20)):
        pool = [r for r in rows if r["predicted_tier"] == pred and r["label"] != 3]
        expected[route] = [dict(pool[i], review_status="not_reviewed")
                           for i in rng.choice(len(pool), size=size, replace=False)]
    result = error_analysis.sample_error_cases(rows, seed=seed)
    assert result == expected
    assert result == error_analysis.sample_error_cases(rows, seed=seed)
    assert rows == before
    for route, count in (("under_route", 30), ("over_route", 20)):
        assert len(result[route]) == len({r["id"] for r in result[route]}) == count
        assert all(r["review_status"] == "not_reviewed" for r in result[route])


@pytest.mark.parametrize("rows,kwargs,counts", [
    ([], {}, (0, 0)),
    ([{"id": "001", "predicted_tier": 0, "label": 2}], {}, (1, 0)),
    (synthetic_rows(), {"n_under": 0, "n_over": 0}, (0, 0)),
])
def test_empty_short_and_zero_budget(rows, kwargs, counts):
    result = error_analysis.sample_error_cases(rows, seed=np.int64(0), **kwargs)
    assert tuple(len(result[r]) for r in ("under_route", "over_route")) == counts
