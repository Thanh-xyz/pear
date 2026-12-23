"""Independent exhaustive reference for finite-scope missing binary outcomes."""
from copy import deepcopy
from itertools import product
import json

import pandas as pd
import pytest

from examples.paired_missing_outcome_bounds_offline import (
    compare_missing_outcome_bounds as compare,
    synthetic_example,
)


def enumeration(left, right, scope):
    indexes = [{r["id"]: r.get("correct") for r in rows} for rows in (left, right)]
    cells = [index.get(i) for index in indexes for i in scope]
    positions = [j for j, value in enumerate(cells) if value is None]
    deltas = []
    for filling in product((False, True), repeat=len(positions)):
        completed = cells.copy()
        for j, value in zip(positions, filling):
            completed[j] = value
        n = len(scope)
        deltas.append((sum(completed[n:]) - sum(completed[:n])) / n)
    return min(deltas), max(deltas)


@pytest.mark.parametrize("values", list(product((False, True, None), repeat=4)))
def test_all_two_id_patterns_exhaustively(values):
    scope = ["001", "1"]
    left = [dict(id=i, correct=v) for i, v in zip(scope, values[:2])]
    right = [dict(id=i, correct=v) for i, v in zip(scope, values[2:])]
    result = compare(left, right, scope_ids=scope)
    assert (result["full_scope"]["lower"], result["full_scope"]["upper"]) == enumeration(left, right, scope)
    swapped = compare(right, left, scope_ids=scope)["full_scope"]
    assert swapped["lower"] == -result["full_scope"]["upper"]
    assert swapped["upper"] == -result["full_scope"]["lower"]
    if None not in values:
        assert result["full_scope"]["lower"] == result["full_scope"]["upper"] == result["complete_pairs"]["delta"]


def test_asymmetric_missingness_enumeration_and_states():
    result = synthetic_example()
    assert result["complete_pairs"] == {"delta": 1, "n": 1, "coverage_of_scope": .25, "ids": ["001"]}
    assert result["full_scope"] == {"lower": -.5, "upper": .25, "n": 4}
    left = [dict(id="001", correct=False)] + [dict(id=str(i), correct=True) for i in (2, 3, 4)]
    right = [dict(id="001", correct=True), dict(id="2", correct=None)]
    assert enumeration(left, right, result["scope_ids"]) == (-.5, .25)
    assert result["right"] == {"n_present": 2, "n_absent": 2, "n_present_unknown": 1, "n_known": 1}
    assert [p["right_state"] for p in result["pairs"]] == ["known", "unknown", "absent", "absent"]


def test_both_absent_no_complete_and_unknown_not_wrong():
    for left, right in (([], []), ([{"id": "x", "correct": None}], [])):
        result = compare(left, right, scope_ids=["x", "absent-both"])
        assert result["complete_pairs"]["delta"] is None
        assert result["complete_pairs"]["n"] == result["complete_pairs"]["coverage_of_scope"] == 0
        assert (result["full_scope"]["lower"], result["full_scope"]["upper"]) == (-1, 1)
        json.dumps(result, allow_nan=False)


def test_pandas_order_verbatim_ids_and_no_mutation():
    left = [{"id": "001", "correct": True}, {"id": "1", "correct": None}]
    right = [{"id": "1", "correct": False}, {"id": "001", "correct": False}]
    before = deepcopy((left, right))
    expected = compare(left, right, scope_ids=["001", "1"])
    frame = pd.DataFrame(left).astype({"correct": "boolean"})
    saved = frame.copy(deep=True)
    assert compare(frame, right[::-1], scope_ids=["1", "001"]) == expected
    assert (left, right) == before
    pd.testing.assert_frame_equal(frame, saved)
    assert expected["n_scope"] == 2


@pytest.mark.parametrize("metadata", [{"error": "timeout"}, {"answer_text": " "}, {"answer_text": None}])
def test_failed_response_masks_stale_correctness_without_mutation(metadata):
    left = [dict(id="x", correct=False, **metadata)]
    saved = deepcopy(left)
    result = compare(left, [{"id": "x", "correct": True}], scope_ids=["x"])
    assert result["left"]["n_present_unknown"] == 1
    assert result["full_scope"] == {"lower": 0, "upper": 1, "n": 1}
    assert left == saved


@pytest.mark.parametrize("scope", [None, [], "x", {"x"}, ["x", "x"], [1], [None], [""], [" "]])
def test_invalid_scope(scope):
    with pytest.raises(ValueError):
        compare([], [], scope_ids=scope)


def test_scope_required():
    with pytest.raises(TypeError):
        compare([], [])


@pytest.mark.parametrize("rows", [
    [{"id": "x"}, {"id": "x"}], [{"id": 1}], [{"id": ""}],
    [{"id": " "}], [{}], [None], [{"id": "out-of-scope"}],
    *[[{"id": "x", "correct": v}] for v in (0, 1, "false", [], {}, float("nan"))],
    [{"id": "x", "error": True}], [{"id": "x", "answer_text": 1}],
])
def test_invalid_rows_on_either_side(rows):
    for left, right in ((rows, []), ([], rows)):
        with pytest.raises(ValueError):
            compare(left, right, scope_ids=["x"])
