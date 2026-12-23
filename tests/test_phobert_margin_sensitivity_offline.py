import math

import numpy as np
import pandas as pd
import pytest

from examples import phobert_margin_sensitivity_offline as harness
from src.routers.phobert import PhoBERTRouter


@pytest.fixture
def result(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Offline harness must not load a checkpoint or tokenizer")

    monkeypatch.setattr(PhoBERTRouter, "_load_local_checkpoint", forbidden)
    monkeypatch.setattr(PhoBERTRouter, "_load_pytorch_logits_fn", forbidden)
    monkeypatch.setattr(PhoBERTRouter, "_load_onnx_logits_fn", forbidden)
    return harness.run_sensitivity()


def test_independent_sigmoid_and_cheapest_eligible(result):
    # Independent scalar oracle, not Router.route or a softmax-based classifier.
    for row in result["details"].itertuples():
        scores = row.perturbed_probabilities
        expected = next((tier for tier, p in enumerate(scores) if p >= 0.5), 2)
        assert row.perturbed_tier == expected
    zero = result["details"].query("noise_level == 0 and trial == 0")
    assert zero.perturbed_tier.tolist() == [0, 0, 2, 0, 0, 2]
    for row, (_, logits, _) in zip(zero.itertuples(), harness.FIXTURES):
        np.testing.assert_allclose(row.perturbed_probabilities,
                                   [1 / (1 + math.exp(-x)) for x in logits])
    exact = zero.set_index("fixture_id").loc["exact_threshold"]
    assert exact.perturbed_probabilities[0] == 0.5
    assert exact.perturbed_tier == 0
    multiple = zero.set_index("fixture_id").loc["multiple_eligible"]
    assert sum(multiple.perturbed_probabilities) > 1
    assert np.argmax(multiple.perturbed_probabilities) == 2
    assert multiple.perturbed_tier == 0


def test_denominators_zero_and_small_error_flip(result):
    table = result["table"]
    assert table.noise_level.tolist() == list(harness.LEVELS)
    assert table.decision_denominator.tolist() == [96] * 4
    assert table.probability_denominator.tolist() == [288] * 4
    assert table.route_changes.tolist() == [0, 24, 24, 24]
    assert len(result["details"]) == 384
    zero = table.iloc[0]
    assert zero.max_abs_probability_delta == 0
    assert zero.mean_abs_probability_delta == 0
    changed = result["details"].query("noise_level == 0.00001 and changed")
    assert len(changed) == 24
    assert changed.max_abs_probability_delta.max() < 0.000003
    stable = result["details"].query(
        "fixture_id in ['far_local', 'multiple_eligible', 'fallback_pro']")
    assert not stable.changed.any()


def test_bounded_noise_and_aggregates(result):
    details = result["details"]
    assert (details.max_abs_logit_delta <= details.noise_level).all()
    # Sigmoid is 1/4-Lipschitz for the locked temperature 1.
    assert (details.max_abs_probability_delta <= details.noise_level / 4 + 1e-15).all()
    for row in result["table"].itertuples():
        group = details[details.noise_level == row.noise_level]
        assert row.route_change_rate == group.changed.mean()
        errors = np.abs(np.asarray(group.perturbed_probabilities.tolist())
                        - np.asarray(group.baseline_probabilities.tolist()))
        assert row.mean_abs_probability_delta == pytest.approx(errors.mean())
        assert row.max_abs_probability_delta == errors.max()
        transitions = result["transitions"].query("noise_level == @row.noise_level")
        assert transitions["count"].sum() == row.decision_denominator


def test_repeatable_locked_spec(result):
    repeated = harness.run_sensitivity()
    assert result["seed"] == 206
    assert result["model_inference_measured"] is False
    assert result["fixture_sha256"] == harness.fixture_hash()
    assert len(result["fixture_sha256"]) == 64
    for key in ("table", "details", "transitions"):
        pd.testing.assert_frame_equal(result[key], repeated[key])
