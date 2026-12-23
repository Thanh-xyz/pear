"""Offline population calculation tests: no torch, model or API calls."""
import numpy as np
import pytest

from examples.phobert_pos_weight_scores_offline import (
    build_demo,
    expected_weighted_bce,
    ideal_probability_from_score,
    ideal_weighted_score,
    illustrative_route,
)


def test_unit_weight_is_identity_including_boundaries():
    p = np.array([0, 0.01, 0.6, 0.75, 0.9, 1])
    np.testing.assert_allclose(ideal_weighted_score(p, 1), p)
    np.testing.assert_allclose(ideal_probability_from_score(p, 1), p)


@pytest.mark.parametrize("weight", [0.25, 0.5, 1, 2, 3, 10])
def test_analytic_optimum_against_independent_loss_and_derivative(weight):
    p = np.array([0.05, 0.3, 0.6, 0.75, 0.9])
    q = ideal_weighted_score(p, weight)
    z = np.log(q / (1 - q))
    direct_loss = -weight * p * np.log(q) - (1 - p) * np.log1p(-q)
    loss = expected_weighted_bce(z, p, weight)
    np.testing.assert_allclose(loss, direct_loss, atol=1e-13)
    h = 1e-5
    derivative = (expected_weighted_bce(z + h, p, weight)
                  - expected_weighted_bce(z - h, p, weight)) / (2 * h)
    np.testing.assert_allclose(derivative, 0, atol=1e-9)
    for delta in [-2, -0.1, 0.1, 2]:
        assert np.all(expected_weighted_bce(z + delta, p, weight) > loss)
    np.testing.assert_allclose(ideal_probability_from_score(q, weight), p)
    np.testing.assert_allclose(z, np.log(p / (1 - p)) + np.log(weight))


def test_fixture_has_three_tiers_and_two_routing_witnesses():
    frame = build_demo()
    assert len(frame) == 9
    cases = frame.groupby("case", sort=False)
    assert cases.size().tolist() == [3, 3, 3]
    for _, rows in cases:
        assert rows.tier.tolist() == ["local", "flash", "pro"]
        np.testing.assert_allclose(rows.p_original, [0.6, 0.75, 0.9])
        np.testing.assert_allclose(rows.p_ideal_recovered, rows.p_original)
        assert rows.route_original.eq("flash").all()
        assert rows.route_ideal_recovered.eq("flash").all()
    routes = cases.route_weighted.first().to_dict()
    assert routes == {"unit_control": "flash", "promote_local": "local",
                      "suppress_early": "pro"}
    np.testing.assert_allclose(frame.loss_numeric_derivative, 0, atol=1e-9)


def test_weight_direction_and_endpoint_limits():
    assert ideal_weighted_score(0.6, 3) > 0.6
    assert ideal_weighted_score(0.6, 0.5) < 0.6
    np.testing.assert_array_equal(ideal_weighted_score([0, 1], [3, 0.5]), [0, 1])
    np.testing.assert_array_equal(ideal_probability_from_score([0, 1], [3, 0.5]), [0, 1])


def test_routing_threshold_boundary_and_pro_fallback():
    assert illustrative_route([0.7, 0.9, 0.9]) == "local"
    assert illustrative_route([0.6, 0.7, 0.9]) == "flash"
    assert illustrative_route([0.1, 0.2, 0.3]) == "pro"


@pytest.mark.parametrize("weight", [0, -1, np.nan, np.inf])
def test_reject_invalid_weights(weight):
    for function in [ideal_weighted_score, ideal_probability_from_score]:
        with pytest.raises(ValueError, match="pos_weight"):
            function(0.6, weight)


@pytest.mark.parametrize("probability", [-0.1, 1.1, np.nan, np.inf])
def test_reject_invalid_probabilities(probability):
    for function in [ideal_weighted_score, ideal_probability_from_score]:
        with pytest.raises(ValueError, match="probability"):
            function(probability, 1)


def test_reject_invalid_route_shape_and_threshold():
    with pytest.raises(ValueError):
        illustrative_route([0.6, 0.9])
    for threshold in [-0.1, 1.1, np.nan, True]:
        with pytest.raises(ValueError):
            illustrative_route([0.6, 0.75, 0.9], threshold)
