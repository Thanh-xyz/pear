"""AP040: synthetic identity fixtures only, not human-reviewed ratings."""
from copy import deepcopy
from itertools import permutations
import json

import pytest

from eval.chain_eval import RUBRIC_CRITERIA, SAME_FAMILY_BIAS_NOTE, compute_judge_agreement


def score(sample_id="001", mode="full", value=3):
    return {"id": sample_id, "mode": mode, **dict.fromkeys(RUBRIC_CRITERIA, value)}


def test_permutation_invariance_and_inputs_unchanged():
    human = [score("001", value=1), score("1", value=5), score("001", "hint", 2)]
    judge = [score("001", value=2), score("1", value=4), score("001", "hint", 2)]
    before = deepcopy((human, judge))
    expected = compute_judge_agreement(human, judge)
    for h_order in permutations(human):
        for j_order in permutations(judge):
            assert compute_judge_agreement(h_order, j_order) == expected
    assert (human, judge) == before
    assert expected["n_samples"] == 3
    assert expected["overall"]["exact_agreement"] == pytest.approx(1 / 3)
    assert expected["same_family_bias_note"] == SAME_FAMILY_BIAS_NOTE


@pytest.mark.parametrize("side", ["human", "judge"])
@pytest.mark.parametrize("field", ["id", "mode"])
@pytest.mark.parametrize("bad", [None, "", "  ", 1, True, [], {}])
def test_invalid_identity_on_either_side(side, field, bad):
    human = [score(), score("other", "hint")]
    judge = deepcopy(human)
    (human if side == "human" else judge)[1][field] = bad
    before = deepcopy((human, judge))
    with pytest.raises(ValueError, match=f"Invalid {side}"):
        compute_judge_agreement(human, judge)
    assert (human, judge) == before


@pytest.mark.parametrize("side", ["human", "judge"])
@pytest.mark.parametrize("field", ["id", "mode"])
@pytest.mark.parametrize("partial", [False, True])
def test_missing_metadata_never_falls_back_to_zip(side, field, partial):
    human = [score(), score("other", "hint")]
    judge = deepcopy(human)
    rows = human if side == "human" else judge
    for row in rows[:1] if partial else rows:
        del row[field]
    with pytest.raises(ValueError, match=f"Invalid {side}"):
        compute_judge_agreement(human, judge)


def test_both_sides_missing_metadata_rejected():
    rows = [dict.fromkeys(RUBRIC_CRITERIA, 5)]
    with pytest.raises(ValueError):
        compute_judge_agreement(rows, deepcopy(rows))


@pytest.mark.parametrize("side", ["human", "judge"])
def test_duplicate_keys_rejected_even_with_equal_lengths(side):
    human = [score(), score("other")]
    judge = deepcopy(human)
    rows = human if side == "human" else judge
    rows[1] = deepcopy(rows[0])
    with pytest.raises(ValueError, match=f"Duplicate {side} score key"):
        compute_judge_agreement(human, judge)


@pytest.mark.parametrize("human,judge", [
    ([score()], []),
    ([], [score()]),
    ([score()], [score(), score("extra")]),
    ([score(), score("missing")], [score()]),
    ([score()], [score("different")]),
    ([score()], [score(mode="hint")]),
    ([score("001")], [score("1")]),
])
def test_key_sets_must_match_exactly(human, judge):
    with pytest.raises(ValueError, match="Score key sets differ"):
        compute_judge_agreement(human, judge)


@pytest.mark.parametrize("side", ["human", "judge"])
def test_unknown_mode_and_nonmapping_record_rejected(side):
    for bad in (score(mode="FULL"), score(mode="other"), None, []):
        human, judge = [score()], [score()]
        (human if side == "human" else judge)[0] = bad
        with pytest.raises(ValueError, match=f"Invalid {side}"):
            compute_judge_agreement(human, judge)


def test_custom_identity_fields():
    human = [{"sample": "001", "tutor": "hint", **dict.fromkeys(RUBRIC_CRITERIA, 4)}]
    assert compute_judge_agreement(human, deepcopy(human), id_key="sample", mode_key="tutor")["n_samples"] == 1


@pytest.mark.parametrize("rows", [[], [score()], [score(), score("other")]])
def test_undefined_correlations_remain_json_null(rows):
    result = compute_judge_agreement(rows, deepcopy(rows))
    assert result["n_samples"] == len(rows)
    stats = [result["overall"], *result["by_criterion"].values()]
    for values in stats:
        assert values["pearson"] is None
        assert values["spearman"] is None
        if not rows:
            assert all(value is None for key, value in values.items() if key != "n_pairs")
    encoded = json.dumps(result, allow_nan=False)
    assert '"pearson": null' in encoded
