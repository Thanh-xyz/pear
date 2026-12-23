"""AP183: real estimators, synthetic data, no nullable/coverage policy changes."""

import socket
from unittest.mock import patch

import numpy as np
import pytest

from examples import calibration_fit_isolation_offline as example
from src.routers import threshold


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Offline regression must not access the network")
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket.socket, "connect", denied)


def test_fixture_provenance_and_actual_transformations():
    calibration, evaluation = example.make_fixture()
    assert example.make_fixture() == (calibration, evaluation)
    assert (len(calibration), len(evaluation)) == (48, 19)
    for key in ("id", "question"):
        assert len({r[key] for r in calibration + evaluation}) == 67
    assert all(r["review_status"] == "not_reviewed" for r in calibration + evaluation)
    for tier in example.TIERS:
        assert {r[f"correct_{tier}"] for r in calibration} == {0, 1}
    for mode in ("invert", "permute"):
        changed = example.change_labels(evaluation, mode)
        assert changed != evaluation
        for original, transformed in zip(evaluation, changed):
            assert {k: v for k, v in original.items() if not k.startswith("correct_")} == {
                k: v for k, v in transformed.items() if not k.startswith("correct_")}


@pytest.mark.parametrize("method", ["platt", "isotonic"])
def test_fit_receives_only_calibration_scores_and_labels(method):
    calibration, evaluation = example.make_fixture()
    with patch.object(threshold, "fit_tier_calibrator", wraps=threshold.fit_tier_calibrator) as spy:
        result = example.run_control(method)
    # Three calibration-only fits, then one intentionally label-inverted fit.
    assert spy.call_count == 12
    for index, call in enumerate(spy.call_args_list):
        tier_index = index % 3
        key = f"correct_{example.TIERS[tier_index]}"
        expected = [r[key] for r in calibration]
        if index >= 9:
            expected = [1 - label for label in expected]
        np.testing.assert_array_equal(call.args[0], [r["scores"][tier_index] for r in calibration])
        assert call.args[1] == expected
        assert len(call.args[1]) == 48  # Not the 19 evaluation labels or 67 pooled labels.
        assert call.kwargs == {"method": method}
    for metadata in result["state_before"]["metadata"].values():
        assert metadata["fallback"] is None
        assert metadata["n_valid"] == 48
        assert metadata["n_positive"] > 0 and metadata["n_negative"] > 0
    # Independent direct public API reference, outside the spy-count window.
    for j, tier in enumerate(example.TIERS):
        reference = threshold.fit_tier_calibrator(
            [r["scores"][j] for r in calibration],
            [r[f"correct_{tier}"] for r in calibration], method=method,
        )
        np.testing.assert_allclose(np.asarray(result["predictions"])[:, j],
                                   reference.predict([r["scores"][j] for r in evaluation]),
                                   rtol=0, atol=example.ATOL)


@pytest.mark.parametrize("method", ["platt", "isotonic"])
def test_evaluation_labels_order_and_fitted_parameters_are_isolated(method):
    result = example.run_control(method)
    baseline = np.asarray(result["predictions"])
    assert baseline.shape == (19, 3)
    assert np.isfinite(baseline).all()
    assert ((baseline >= 0) & (baseline <= 1)).all()
    assert result["state_before"] == result["state_after"]
    for predictions in [*result["variants"].values(), result["reordered_restored"]]:
        np.testing.assert_allclose(predictions, baseline, rtol=0, atol=example.ATOL)
    assert result["negative_max_delta"] > 0.05
    assert not np.allclose(result["negative_predictions"], baseline, rtol=0, atol=example.ATOL)
