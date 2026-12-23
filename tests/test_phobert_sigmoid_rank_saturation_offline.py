import warnings

import numpy as np
import pytest

from examples.phobert_sigmoid_rank_saturation_offline import (
    TIERS, make_fixture, pair_counts, run_diagnostic,
)
from src.routers.phobert import _sigmoid


def test_fixture_identity_and_finite_helper_probabilities():
    frame = make_fixture()
    assert len(frame) == 24
    assert frame.question_id.nunique() == 8
    assert not frame.duplicated(["question_id", "tier"]).any()
    assert set(frame.tier) == set(TIERS)
    assert frame.synthetic.all()
    assert frame.logit.dtype == np.dtype("float64")
    assert np.isfinite(frame[["logit", "probability"]]).all().all()
    assert frame.probability.between(0, 1).all()
    np.testing.assert_array_equal(frame.probability, _sigmoid(frame.logit.to_numpy()))


@pytest.mark.parametrize("scenario,expected_ties", [
    ("moderate_control", 0), ("positive_saturation", 6),
])
def test_rank_control_and_saturation_witness(scenario, expected_ties):
    frame = make_fixture()
    for tier in TIERS:
        group = frame[(frame.scenario == scenario) & (frame.tier == tier)]
        assert np.all(np.diff(group.logit) > 0)
        assert pair_counts(group.correctness, group.probability)["tied_all_pairs"] == expected_ties
        if scenario == "positive_saturation":
            np.testing.assert_array_equal(group.probability, np.ones(4))
        else:
            assert np.all(np.diff(group.probability) > 0)


@pytest.mark.parametrize("tier,expected_auc,concordant,discordant", [
    ("local", 1.0, 4, 0), ("flash", 0.0, 0, 4), ("pro", 0.5, 2, 2),
])
def test_expected_pair_counts_and_library_auc(tier, expected_auc, concordant, discordant):
    manifest, _, summary = run_diagnostic()
    assert manifest["synthetic_only"] and not manifest["model_inference_measured"]
    assert len(manifest["fixture_sha256"]) == 64
    assert manifest == run_diagnostic()[0]
    for row in summary[summary.tier == tier].to_dict("records"):
        saturated = row["scenario"] == "positive_saturation" and row["score"] == "probability"
        assert row["n_cross_label_pairs"] == 4
        assert row["concordant"] == (0 if saturated else concordant)
        assert row["discordant"] == (0 if saturated else discordant)
        assert row["tied_cross_label"] == (4 if saturated else 0)
        assert row["auc_pairwise"] == (0.5 if saturated else expected_auc)
        assert row["auc_sklearn"] == pytest.approx(row["auc_pairwise"], abs=1e-15)


def test_no_nans_infinities_or_overflow_warnings_even_at_extremes():
    with warnings.catch_warnings(record=True) as caught, np.errstate(over="raise", invalid="raise"):
        warnings.simplefilter("always")
        run_diagnostic()
        probabilities = _sigmoid(np.array([-1000., -43., -2., 0., 2., 43., 1000.]))
    assert not caught
    assert np.isfinite(probabilities).all()
    assert probabilities[0] == 0 and probabilities[-1] == 1


@pytest.mark.parametrize("labels,scores", [
    ([0, 0], [1, 2]), ([0, 1], [1, np.nan]), ([0, 1], [1]),
    ([0, 2], [1, 2]), ([], []),
])
def test_pairwise_preconditions(labels, scores):
    with pytest.raises(ValueError):
        pair_counts(labels, scores)
