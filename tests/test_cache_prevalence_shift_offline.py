"""Network-denied tests for the fixed-lookup prior-shift example."""
import copy
import socket

import pytest

from eval.cache_eval import evaluate_cache_thresholds
from examples import cache_prevalence_shift_offline as demo


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("network forbidden in offline analysis")
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)


def test_real_evaluator_and_fixed_inputs():
    pairs = demo.fixture_pairs()
    before = copy.deepcopy(pairs)
    report = demo.run_example()
    reference = evaluate_cache_thresholds(pairs, thresholds=(demo.THETA,),
                                         require_same_numbers_options=(True,))[0]
    assert pairs == before
    assert report["theta"] == .95
    assert len(report["corpus"]) == 3
    assert report["corpus_sha256"] == demo.fingerprint(demo.corpus_for(pairs))
    assert {o["outcome"] for o in report["observations"]} == {
        "correct_entry", "wrong_entry", "false_hit", "miss"}
    assert report["conditional_rates"] == dict(correct_given_paraphrase=.5,
                                                wrong_given_paraphrase=.5,
                                                false_given_adversarial=.5)
    assert reference["correct_hit_precision"] == pytest.approx(1 / 3)
    assert reference["precision"] == .5  # Intentionally NOT the desired metric.
    assert report["native_correct_hit_precision"] == reference["correct_hit_precision"]
    assert len(report["rows"]) >= 5
    assert report["rows"][0]["correct_entry_precision"] == 0
    assert report["rows"][-1]["correct_entry_precision"] == .5
    for row in report["rows"]:
        assert row["corpus_sha256"] == report["corpus_sha256"]
        assert row["theta"] == report["theta"]
        assert row["conditional_rates"] == report["conditional_rates"]
        p = row["paraphrase_weight"]
        assert row["adversarial_weight"] == 1 - p
        assert row["expected_hits_per_request"] == pytest.approx(.5 + .5 * p)
        assert row["correct_entry_precision"] == pytest.approx(p / (1 + p))
    assert demo.run_example() == report  # No timing fields or stochastic encoders.


def test_rational_replication_real_evaluator_preserves_corpus_order():
    pairs = demo.fixture_pairs()
    report = demo.run_example()
    for check in report["replication_checks"]:
        replicated = [pair for pair in pairs for _ in range(
            check["paraphrase_copies"] if pair["is_paraphrase"] else check["adversarial_copies"])]
        assert demo.corpus_for(replicated) == demo.corpus_for(pairs)
        reference = evaluate_cache_thresholds(replicated, thresholds=(demo.THETA,),
                                             require_same_numbers_options=(True,))[0]
        assert reference["cache_size"] == 3
        assert reference["correct_hit_precision"] == pytest.approx(check["counted_precision"])
        assert reference["evaluated_hits"] == check["hits"]


def test_zero_hits_is_null_and_rates_not_mutated():
    rates = dict(correct_given_paraphrase=0., wrong_given_paraphrase=0.,
                 false_given_adversarial=0.)
    before = rates.copy()
    for p in (0, .25, .5, .75, 1):
        row = demo.project_prevalence(p, rates)
        assert row["expected_hits_per_request"] == 0
        assert row["correct_entry_precision"] is None
    assert rates == before


@pytest.mark.parametrize("p", [-.1, 1.1, float("nan"), float("inf"), True, "0.5", None])
def test_invalid_prevalence(p):
    with pytest.raises(ValueError):
        demo.project_prevalence(p, dict(correct_given_paraphrase=.5,
                                       wrong_given_paraphrase=.5, false_given_adversarial=.5))


def test_invalid_rates():
    with pytest.raises(ValueError):
        demo.project_prevalence(.5, dict(correct_given_paraphrase=.8,
                                        wrong_given_paraphrase=.8, false_given_adversarial=.5))
