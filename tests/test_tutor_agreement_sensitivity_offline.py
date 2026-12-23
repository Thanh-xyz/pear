"""Synthetic methodology only; no human review or Tutor quality claims."""
from copy import deepcopy
import json

import pytest

from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_review_packet import build_tutor_review_packet, validate_tutor_review_packet
from examples.tutor_agreement_sensitivity_offline import (
    ARMS, build_fixture, descriptive_table, fixture_ratings, run_example,
    synthetic_contract_check,
)


def aggregate(arm):
    return arm["descriptive_table"][0]


def test_packet_modes_rubric_identity_and_determinism():
    output = run_example()
    packet = output["packet"]
    assert output == run_example()
    assert tuple(output["arms"]) == ARMS
    assert validate_tutor_review_packet(packet)["n_not_reviewed"] == 8
    assert {i["payload"]["mode"] for i in packet["items"]} == {"hint", "full"}
    assert len({i["payload_hash"] for i in packet["items"]}) == 8
    assert all(set(i["payload"]["rubric"]) == set(RUBRIC_CRITERIA) for i in packet["items"])
    for arm in output["arms"].values():
        assert all(r["reviewer_kind"] == "fixture" for r in arm["reference_fixture"] + arm["judge_fixture"])
    json.dumps(output, allow_nan=False)


@pytest.mark.parametrize("name,exact,difference", [("identical", 1, 0), ("level_shift", 0, 1)])
def test_high_correlation_does_not_imply_same_score(name, exact, difference):
    arm = run_example()["arms"][name]
    agreement = arm["contract"]["agreement"]
    for stats in [agreement["overall"], *agreement["by_criterion"].values()]:
        assert stats["pearson"] == pytest.approx(1)
        assert stats["spearman"] == pytest.approx(1)
        assert stats["exact_agreement"] == exact
    for row in arm["descriptive_table"]:
        assert row["exact_agreement"] == exact
        assert row["signed_difference_judge_minus_reference"] == difference
        assert row["absolute_difference"] == difference
        assert row["coverage"] == 1
    assert aggregate(arm)["n_pairs"] == 32


def test_ceiling_exact_agreement_and_undefined_correlation():
    arm = run_example()["arms"]["ceiling"]
    agreement = arm["contract"]["agreement"]
    for stats in [agreement["overall"], *agreement["by_criterion"].values()]:
        assert stats["pearson"] is None
        assert stats["spearman"] is None
        assert stats["exact_agreement"] == 1
    assert aggregate(arm)["absolute_difference"] == 0
    assert '"pearson": null' in json.dumps(agreement, allow_nan=False)


def test_single_pair_correlations_are_null_even_with_score_difference():
    sample = build_fixture()["items"][0]["payload"]
    packet = build_tutor_review_packet([sample], rubric_version="week05-v1")
    reference, judge = fixture_ratings(packet, "level_shift")
    agreement = synthetic_contract_check(packet, reference, judge)["agreement"]
    assert agreement["n_samples"] == 1
    for stats in [agreement["overall"], *agreement["by_criterion"].values()]:
        assert stats["pearson"] is None
        assert stats["spearman"] is None


def test_partial_coverage_is_explicit_and_wrapper_not_silently_bypassed():
    arm = run_example()["arms"]["partial"]
    assert arm["contract"]["status"] == "unsupported_incomplete_ratings"
    assert arm["contract"]["agreement"] is None
    table = {(r["mode"], r["criterion"]): r for r in arm["descriptive_table"]}
    assert table["all", "all"]["n_pairs"] == 27
    assert table["all", "all"]["n_expected_pairs"] == 32
    assert table["full", "all"]["n_pairs"] == 16
    assert table["hint", "all"]["n_pairs"] == 11
    assert table["hint", "natural_vi"]["n_pairs"] == 2
    assert table["hint", "natural_vi"]["coverage"] == .5
    assert table["all", "all"]["exact_agreement"] == 1


def test_permutation_and_no_mutation():
    packet = build_fixture()
    reference, judge = fixture_ratings(packet, "level_shift")
    before = deepcopy((packet, reference, judge))
    assert synthetic_contract_check(packet, reference, judge) == synthetic_contract_check(packet, reference[::-1], judge[::-1])
    assert descriptive_table(packet, reference, judge) == descriptive_table(packet, reference[::-1], judge[::-1])
    assert (packet, reference, judge) == before


def test_zero_observed_pairs_are_not_zero_difference_or_disagreement():
    table = descriptive_table(build_fixture(), [], [])
    assert all(row["n_pairs"] == 0 for row in table)
    assert all(row["exact_agreement"] is None and row["absolute_difference"] is None
               and row["signed_difference_judge_minus_reference"] is None for row in table)
