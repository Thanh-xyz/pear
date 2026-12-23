"""AP313 offline sensitivity and unchanged strict evaluator contract."""
from copy import deepcopy
import json
import socket

import pytest

from eval.chain_eval import RUBRIC_CRITERIA
from eval.tutor_review_packet import compute_packet_agreement
from examples.tutor_rating_attrition_offline import (
    apply_mask, build_fixture, descriptive_analysis, make_masks, offline_only, run_example,
)


def test_offline_deterministic_and_missingness_witness(monkeypatch):
    def denied(*args, **kwargs):
        pytest.fail("Network attempted")
    monkeypatch.setattr(socket, "socket", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    result = run_example()
    assert result == run_example()
    json.dumps(result, allow_nan=False)
    assert result["full_agreement"]["table"][0]["exact_agreement"] == .5
    high, low = result["arms"].values()
    assert high["n_missing_judge_cells"] == low["n_missing_judge_cells"] == 16
    assert high["complete_case"]["table"][0]["exact_agreement"] == 1
    assert low["complete_case"]["table"][0]["exact_agreement"] == 0
    for arm in (high, low):
        for row in arm["complete_case"]["table"]:
            assert row["coverage"] == .5
            assert row["n_pairs"] * 2 == row["n_expected_pairs"]
            assert row["n_reference_observed"] == row["n_expected_pairs"]
        assert arm["complete_case"]["table"][0]["n_pairs"] == 16
    with offline_only(), pytest.raises(RuntimeError, match="network disabled"):
        socket.create_connection(("example.invalid", 443))


def test_identity_join_no_mutation_and_packet_rubric():
    fixture = build_fixture()
    before = deepcopy(fixture)
    assert {i["payload"]["mode"] for i in fixture["packet"]["items"]} == {"hint", "full"}
    assert all(set(r["scores"]) == set(RUBRIC_CRITERIA)
               for rows in fixture["ratings"].values() for r in rows)
    for mask in make_masks(fixture).values():
        ratings = apply_mask(fixture, mask)
        saved = deepcopy(ratings)
        original = descriptive_analysis(fixture, ratings)
        ratings = {k: rows[::-1] for k, rows in ratings.items()}
        assert descriptive_analysis(fixture, ratings) == original
        assert {k: v[::-1] for k, v in ratings.items()} == saved
    assert fixture == before


@pytest.mark.parametrize("damage", ["hash", "duplicate", "score"])
def test_bad_join_or_changed_score_rejected(damage):
    fixture = build_fixture()
    ratings = deepcopy(fixture["ratings"])
    if damage == "hash":
        ratings["judge"][0]["payload_hash"] = "stale"
    elif damage == "duplicate":
        ratings["judge"].append(deepcopy(ratings["judge"][0]))
    else:
        ratings["judge"][0]["scores"]["clarity"] = 0
    with pytest.raises(ValueError):
        descriptive_analysis(fixture, ratings)


def test_null_not_zero_no_imputation_and_locked_fixture():
    fixture = build_fixture()
    empty = descriptive_analysis(fixture, {"reference": [], "judge": []})
    assert all(r["n_pairs"] == 0 and r["exact_agreement"] is None
               and r["pearson"] is None and r["mae"] is None for r in empty["table"])
    # Keep only id 001: identical constants, correlation undefined not zero.
    constant = {s: [r for r in rows if r["id"] == "001"]
                for s, rows in fixture["ratings"].items()}
    row = descriptive_analysis(fixture, constant)["table"][0]
    assert row["exact_agreement"] == 1 and row["pearson"] is None and row["spearman"] is None
    fixture["ratings"]["judge"][0]["scores"]["clarity"] = 2
    with pytest.raises(ValueError, match="Locked"):
        make_masks(fixture)


def test_official_evaluator_still_rejects_missing_ratings():
    fixture = build_fixture()
    for mask in make_masks(fixture).values():
        ratings = apply_mask(fixture, mask)
        # Copies ONLY assert API roles to reach completeness validation, not authorship.
        for side, kind in (("reference", "human"), ("judge", "judge")):
            for row in ratings[side]:
                row["reviewer_kind"] = kind
        with pytest.raises(ValueError, match="Complete rubric scores"):
            compute_packet_agreement(fixture["packet"], ratings["reference"], ratings["judge"],
                                     config="AP313-synthetic")
        ratings["judge"] = [r for r in ratings["judge"] if r["scores"]]
        with pytest.raises(ValueError, match="Missing packet ratings"):
            compute_packet_agreement(fixture["packet"], ratings["reference"], ratings["judge"],
                                     config="AP313-synthetic")


def test_invalid_mask_rejected():
    fixture = build_fixture()
    mask = next(iter(make_masks(fixture).values()))
    for bad in (mask + mask[:1], [("stale",) * 5]):
        with pytest.raises(ValueError):
            apply_mask(fixture, bad)
