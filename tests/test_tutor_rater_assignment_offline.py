from copy import deepcopy
import json
from unittest.mock import patch

import pytest

from eval.chain_eval import RUBRIC_CRITERIA
from examples.tutor_rater_assignment_offline import (
    CONFIGS, RATERS, analyze_panel, build_fixture, run_example,
)


def test_assignment_reverses_raw_conclusion_and_counts():
    with patch("socket.socket", side_effect=AssertionError("offline only")):
        result = run_example()
    panels = result["panels"]
    assert panels["unbalanced"]["raw_delta_B_minus_A"] == -0.5
    assert panels["crossed"]["paired_delta_B_minus_A"] == 1
    assert (panels["crossed"]["n_items"], panels["crossed"]["n_ratings"],
            panels["crossed"]["n_pairs"]) == (4, 16, 8)
    assert panels["crossed"]["n_paired_items"] == 4
    assert panels["crossed"]["n_paired_raters"] == 2
    assert [r["mean_score"] for r in panels["unbalanced"]["raw"]] == [3.25, 2.75]
    assert [r["n_ratings"] for r in panels["unbalanced"]["coverage"]] == [3, 1, 1, 3]
    assert result["review_status"] == "not_reviewed"
    assert result["human_judge_agreement"] is None
    assert json.loads(json.dumps(result, allow_nan=False)) == result


def test_permutation_invariance_and_no_mutation():
    packet, panels = build_fixture()
    before = deepcopy((packet, panels))
    for rows in panels.values():
        assert analyze_panel(packet, rows) == analyze_panel(packet, rows[::-1])
    assert (packet, panels) == before
    assert run_example() == run_example()


def test_within_rater_shift_cancels_in_observed_pairs():
    packet, panels = build_fixture()
    shifted = deepcopy(panels["crossed"])
    for r in shifted:
        shift = -1 if r["reviewer"] == RATERS[0] else 1
        r["scores"] = {k: v + shift for k, v in r["scores"].items()}
    for criterion in RUBRIC_CRITERIA:
        original = analyze_panel(packet, panels["crossed"], criterion=criterion)
        changed = analyze_panel(packet, shifted, criterion=criterion)
        assert changed["paired_delta_B_minus_A"] == original["paired_delta_B_minus_A"]
        assert [r["delta_B_minus_A"] for r in changed["pairs"]] == [1] * 8


@pytest.mark.parametrize("panel", ["unbalanced", "no_overlap"])
def test_absent_pairs_not_identifiable_and_missing_means_null(panel):
    packet, panels = build_fixture()
    result = analyze_panel(packet, panels[panel])
    assert result["n_pairs"] == 0
    assert result["paired_delta_B_minus_A"] is None
    assert result["status"] == "not_identifiable_no_pairs"
    if panel == "no_overlap":
        absent = [r for r in result["coverage"] if not r["n_ratings"]]
        assert len(absent) == 2
        assert all(r["mean_score"] is None and r["n_items"] == 0 for r in absent)


def test_partial_pair_denominator_and_empty_panel():
    packet, panels = build_fixture()
    rows = [r for r in panels["crossed"] if not (
        r["config"] == CONFIGS[1] and r["id"] == "001")]
    result = analyze_panel(packet, rows)
    assert (result["n_ratings"], result["n_pairs"], result["n_paired_items"]) == (14, 6, 3)
    assert result["paired_delta_B_minus_A"] == 1
    empty = analyze_panel(packet, [])
    assert empty["paired_delta_B_minus_A"] is None
    assert empty["raw_delta_B_minus_A"] is None


@pytest.mark.parametrize("bad", ["duplicate", "hash", "score", "bool", "reviewed", "kind", "criterion"])
def test_reject_invalid_evidence(bad):
    packet, panels = build_fixture()
    rows = deepcopy(panels["crossed"])
    if bad == "duplicate":
        rows.append(deepcopy(rows[0]))
    elif bad == "hash":
        rows[0]["payload_hash"] = "wrong"
    elif bad in {"score", "bool"}:
        rows[0]["scores"]["clarity"] = 6 if bad == "score" else True
    elif bad == "reviewed":
        rows[0]["review_status"] = "reviewed"
    elif bad == "kind":
        rows[0]["reviewer_kind"] = "human"
    else:
        rows[0]["scores"].pop("clarity")
    with pytest.raises(ValueError):
        analyze_panel(packet, rows)
