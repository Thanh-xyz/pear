import numpy as np
import pandas as pd
import pytest

from examples.ablation_simultaneous_intervals_offline import (
    VARIANTS, make_fixture, simultaneous_intervals,
)


def test_direct_small_reference_shared_group_draws():
    frame = pd.DataFrame({"id": ["a", "b", "c", "d", "e", "f"],
                          "group_id": ["a", "b", "b", "c", "c", "c"],
                          "baseline": [True, False, True, False, False, True],
                          "v1": [False, True, True, True, False, True],
                          "v2": [True, False, False, False, True, True],
                          "v3": [False, False, True, True, True, False]})
    variants = ("v1", "v2", "v3")
    result = simultaneous_intervals(frame, variants, seed=19, n_resamples=81, alpha=.2)
    rng = np.random.default_rng(19)
    draws = []
    for _ in range(81):
        selected = rng.choice(["a", "b", "c"], size=3, replace=True)
        sample = pd.concat([frame[frame.group_id == g] for g in selected])
        draws.append([sample[v].mean() - sample.baseline.mean() for v in variants])
    observed = np.array([frame[v].mean() - frame.baseline.mean() for v in variants])
    np.testing.assert_allclose(result["bootstrap"], draws, atol=1e-15)
    table = result["table"]
    np.testing.assert_allclose(table.delta_accuracy, observed, atol=1e-15)
    lo, hi = np.quantile(draws, [.1, .9], axis=0)
    np.testing.assert_allclose(table.pairwise_low, lo, atol=1e-15)
    np.testing.assert_allclose(table.pairwise_high, hi, atol=1e-15)
    radius = np.quantile(np.max(np.abs(np.array(draws) - observed), axis=1), .8)
    np.testing.assert_allclose(table.simultaneous_low, observed - radius, atol=1e-15)
    np.testing.assert_allclose(table.simultaneous_high, observed + radius, atol=1e-15)


def test_permutation_and_common_radius():
    frame = make_fixture()
    original = simultaneous_intervals(frame, n_resamples=123)
    permuted = simultaneous_intervals(frame.sample(frac=1, random_state=9),
                                     VARIANTS[::-1], n_resamples=123)
    pd.testing.assert_frame_equal(original["table"].set_index("variant").sort_index(),
                                  permuted["table"].set_index("variant").sort_index())
    pd.testing.assert_frame_equal(original["bootstrap"], permuted["bootstrap"][list(VARIANTS)])
    assert original["metadata"] == permuted["metadata"]
    table = original["table"]
    assert table.simultaneous_radius.nunique() == 1
    np.testing.assert_allclose(table.simultaneous_high - table.delta_accuracy,
                               table.simultaneous_radius)
    np.testing.assert_allclose(table.delta_accuracy - table.simultaneous_low,
                               table.simultaneous_radius)
    assert len(table) == 3
    assert frame.review_status.eq("not_reviewed").all()


@pytest.mark.parametrize("options", [{"alpha": 0}, {"alpha": 1}, {"alpha": float("nan")},
                                     {"alpha": True}, {"seed": -1}, {"seed": True},
                                     {"n_resamples": 1}, {"n_resamples": 2.5},
                                     {"variants": []}, {"variants": ["baseline"]},
                                     {"variants": [VARIANTS[0]] * 2}])
def test_invalid_options(options):
    with pytest.raises(ValueError):
        simultaneous_intervals(make_fixture(), **options)


@pytest.mark.parametrize("defect", ["missing", "numeric", "duplicate", "one_group", "empty"])
def test_invalid_data(defect):
    frame = make_fixture()
    if defect == "missing":
        frame.loc[0, "baseline"] = None
    elif defect == "numeric":
        frame["baseline"] = frame.baseline.astype(int)
    elif defect == "duplicate":
        frame.loc[1, "id"] = frame.loc[0, "id"]
    elif defect == "one_group":
        frame["group_id"] = "one"
    else:
        frame = frame.iloc[:0]
    with pytest.raises(ValueError):
        simultaneous_intervals(frame)
