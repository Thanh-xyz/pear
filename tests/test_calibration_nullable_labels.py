"""Offline regressions: nullable labels are excluded, never converted to zero."""

import numpy as np
import pandas as pd
import pytest

from src.routers.threshold import CalibratedRouter, fit_tier_calibrator
from src.routers.base import Router


def assert_counts(cal, total, valid, skipped, positive, negative):
    meta = cal.metadata
    assert {key: meta[key] for key in (
        "n_total", "n_valid", "n_skipped", "n_positive", "n_negative"
    )} == dict(zip(
        ("n_total", "n_valid", "n_skipped", "n_positive", "n_negative"),
        (total, valid, skipped, positive, negative),
    ))


@pytest.mark.parametrize("method", ["platt", "isotonic"])
@pytest.mark.parametrize("dtype", ["Int64", "boolean"])
def test_nullable_series_matches_explicitly_filtered_fit(method, dtype):
    labels = pd.Series([0, pd.NA, 1, 0, pd.NA, 1], dtype=dtype)
    scores = np.array([0.1, 0.99, 0.8, 0.3, 0.01, 0.9])
    cal = fit_tier_calibrator(scores, labels, method=method)
    reference = fit_tier_calibrator(scores[[0, 2, 3, 5]], [0, 1, 0, 1], method=method)
    assert_counts(cal, 6, 4, 2, 2, 2)
    assert cal.fallback is None
    grid = np.linspace(0, 1, 11)
    np.testing.assert_allclose(cal(grid), reference(grid))


@pytest.mark.parametrize("method", ["platt", "isotonic"])
def test_mixed_missing_sentinels_and_boolean_labels(method):
    labels = pd.Series([pd.NA, None, np.nan, "skipped_cascade", 0, 1, False, True], dtype=object)
    cal = fit_tier_calibrator(np.linspace(0.1, 0.9, 8), labels, method=method)
    assert_counts(cal, 8, 4, 4, 2, 2)
    assert cal.fallback is None


@pytest.mark.parametrize("method", ["platt", "isotonic"])
@pytest.mark.parametrize("dtype", ["Int64", "boolean", "object"])
def test_all_missing_preserves_raw_scores(method, dtype):
    values = [pd.NA, None, np.nan]
    if dtype == "object":
        values.append("skipped_cascade")
    cal = fit_tier_calibrator([0.2] * len(values), pd.Series(values, dtype=dtype), method=method)
    assert_counts(cal, len(values), 0, len(values), 0, 0)
    assert cal.fallback == "no_valid_samples"
    raw = np.array([0.0, 0.25, 0.75, 1.0])
    np.testing.assert_array_equal(cal(raw), raw)


@pytest.mark.parametrize("method", ["platt", "isotonic"])
@pytest.mark.parametrize("dtype", ["Int64", "boolean"])
@pytest.mark.parametrize("target", [0, 1])
def test_nullable_single_class_fallback(method, dtype, target):
    cal = fit_tier_calibrator(
        [0.2, 0.4, 0.8], pd.Series([pd.NA, target, target], dtype=dtype), method=method
    )
    assert_counts(cal, 3, 2, 1, 2 * target, 2 * (1 - target))
    assert cal.fallback == "constant_target"
    np.testing.assert_array_equal(cal([0.1, 0.9]), [target, target])


@pytest.mark.parametrize("method", ["platt", "isotonic"])
@pytest.mark.parametrize("invalid", [
    [], [pd.NA], (0, 1), {"label": 1}, {1}, np.array([0, 1]),
    pd.Series([pd.NA], dtype="Int64"), 2, -1, 0.5, np.inf, "1", "invalid",
])
def test_invalid_labels_raise_clear_value_error(method, invalid):
    # An object Series preserves containers as individual label values.
    labels = pd.Series([pd.NA, invalid], dtype=object)
    with pytest.raises(ValueError, match="tier label|Tier label|1D sequence"):
        fit_tier_calibrator([0.2, 0.8], labels, method=method)


@pytest.mark.parametrize("method", ["platt", "isotonic"])
def test_router_mapping_rows_with_nullable_scalars(method):
    class OfflineRouter(Router):
        def predict_proba(self, questions):
            return np.full((len(questions), 3), 0.5)

    # Mapping records preserve pd.NA even on pandas versions whose DataFrame
    # to_dict converts nullable missing values to None.
    rows = [
        {"question": str(i), "correct_local": label,
         "correct_flash": label, "correct_pro": label}
        for i, label in enumerate([pd.NA, 0, 1])
    ]
    router = CalibratedRouter(OfflineRouter(), method=method).fit_calibration(rows)
    for meta in router.calibration_metadata_.values():
        assert meta["n_total"] == 3
        assert meta["n_valid"] == 2
        assert meta["n_skipped"] == 1
        assert meta["n_positive"] == meta["n_negative"] == 1
