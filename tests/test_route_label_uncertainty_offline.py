"""Synthetic-only independent exhaustive oracle for sharp marginal bounds."""
import copy
import itertools
import json

import pandas as pd
import pytest

from eval.error_analysis import classify_route_error, routing_confusion_matrix
from eval.route_label_uncertainty import ROUTES, routing_label_bounds
from examples.route_label_uncertainty_offline import run_example, synthetic_fixture


def assert_extrema(bound, values):
    assert bound == {"min": min(values), "max": max(values)}


@pytest.mark.parametrize("n,restricted", [(0, False), (1, False), (3, False), (8, False), (8, True)])
def test_exhaustive_all_assignments_every_reported_statistic(n, restricted):
    # 8 IDs, four choices each: 65,536 complete assignments at the largest size.
    rows = [{"id": f"synthetic-{i}", "predicted_tier": i % 3,
             "acceptable_labels": [i % 4, (i + 2) % 4] if restricted else [0, 1, 2, 3]}
            for i in range(n)]
    result = routing_label_bounds(rows)
    observations = {r: [] for r in ROUTES}
    cells = {(p, label): [] for p in range(3) for label in range(4)}
    solvable, contrast = [], []
    for labels in itertools.product(*(row["acceptable_labels"] for row in rows)):
        counts = dict.fromkeys(ROUTES, 0)
        matrix = dict.fromkeys(cells, 0)
        for row, label in zip(rows, labels):
            p = row["predicted_tier"]
            # Independent oracle, including separate label-3 category.
            route = ("unsolvable_label3" if label == 3 else "exact" if p == label
                     else "under_route" if p < label else "over_route")
            counts[route] += 1
            matrix[p, label] += 1
        for route in ROUTES:
            observations[route].append(counts[route])
        for cell in cells:
            cells[cell].append(matrix[cell])
        solvable.append(sum(label != 3 for label in labels))
        contrast.append(counts["under_route"] - counts["over_route"])
    for route in ROUTES:
        assert_extrema(result["count_bounds"][route], observations[route])
        expected = {key: value / n if n else None
                    for key, value in result["count_bounds"][route].items()}
        assert result["rate_bounds_all_valid_pairs"][route] == expected
    for cell in result["confusion_bounds"]["cells"]:
        assert_extrema({k: cell[k] for k in ("min", "max")},
                       cells[cell["predicted_tier"], cell["true_label"]])
    assert_extrema(result["denominators"]["solvable_pairs"], solvable)
    assert_extrema(result["under_minus_over_count_bounds"], contrast)
    assert result["n_total"] == result["n_valid"] == n
    assert result["denominators"]["all_valid_pairs"] == n


def test_singletons_match_existing_classifier_and_confusion_all_pairs():
    rows = [{"id": f"synthetic-{p}-{label}", "predicted_tier": p,
             "acceptable_labels": [label]} for p in range(3) for label in range(4)]
    actual = routing_label_bounds(rows)
    baseline = [{**row, "label": row["acceptable_labels"][0]} for row in rows]
    matrix = routing_confusion_matrix(baseline)["matrix"]
    for cell in actual["confusion_bounds"]["cells"]:
        assert cell["min"] == cell["max"] == matrix.loc[cell["predicted_tier"], cell["true_label"]]
    for route in ROUTES:
        expected = sum(classify_route_error(r["predicted_tier"], r["label"]) == route for r in baseline)
        assert actual["count_bounds"][route] == {"min": expected, "max": expected}
    assert actual["count_bounds"]["unsolvable_label3"] == {"min": 3, "max": 3}


@pytest.mark.parametrize("changes", [
    {"id": None}, {"id": 1}, {"id": ""}, {"id": "  "},
    {"predicted_tier": None}, {"predicted_tier": True}, {"predicted_tier": "1"},
    {"predicted_tier": 3}, {"predicted_tier": -1}, {"predicted_tier": 1.5},
    {"predicted_tier": float("nan")}, {"predicted_tier": float("inf")},
    {"acceptable_labels": None}, {"acceptable_labels": []}, {"acceptable_labels": set()},
    {"acceptable_labels": "12"}, {"acceptable_labels": [None]},
    {"acceptable_labels": [0, True]}, {"acceptable_labels": ["3"]},
    {"acceptable_labels": [4]}, {"acceptable_labels": [-1]},
    {"acceptable_labels": [0.5]}, {"acceptable_labels": [float("nan")]},
    {"acceptable_labels": {"0": 1}}, {"acceptable_labels": [[1]]},
])
def test_invalid_input_rejected_not_imputed(changes):
    row = {**synthetic_fixture()[0], **changes}
    with pytest.raises(ValueError):
        routing_label_bounds([row])


def test_missing_fields_duplicate_ids_and_non_mapping():
    for field in ("id", "predicted_tier", "acceptable_labels"):
        row = synthetic_fixture()[0]
        del row[field]
        with pytest.raises(ValueError):
            routing_label_bounds([row])
    row = synthetic_fixture()[0]
    for rows in ([row, row], [None]):
        with pytest.raises(ValueError):
            routing_label_bounds(rows)


def test_example_certainty_reversal_denominators_and_non_joint_cells():
    result = run_example()
    assert result["certain_under"]["per_id"][0]["certain_route"] == "under_route"
    assert result["direction_can_reverse"]["under_minus_over_count_bounds"] == {"min": -1, "max": 1}
    combined = result["combined"]
    assert combined["denominators"] == {"all_valid_pairs": 3, "solvable_pairs": {"min": 2, "max": 3}}
    assert combined["count_bounds"]["under_route"] == {"min": 1, "max": 2}
    assert combined["per_id"][1]["certain_route"] is None
    flip = result["direction_can_reverse"]["confusion_bounds"]
    assert sum(cell["max"] for cell in flip["cells"]) == 2 > 1
    assert flip["jointly_attainable_not_guaranteed"] is True
    assert "not two realizable gold" in combined["warning"]
    assert json.loads(json.dumps(result, allow_nan=False)) == result


def test_dataframe_set_dedup_order_and_input_immutability():
    rows = synthetic_fixture()
    before = copy.deepcopy(rows)
    result = routing_label_bounds(rows)
    assert rows == before
    assert routing_label_bounds(pd.DataFrame(rows)) == result
    reordered = routing_label_bounds(rows[::-1])
    assert reordered["count_bounds"] == result["count_bounds"]
    assert reordered["confusion_bounds"] == result["confusion_bounds"]
    for collection in ([2, 1, 2], (1, 2), {1, 2}, frozenset([1, 2])):
        assert routing_label_bounds([{**rows[0], "acceptable_labels": collection}]) == routing_label_bounds(rows[:1])
    floats = [{"id": "synthetic-floats", "predicted_tier": 0.0, "acceptable_labels": [1.0]}]
    assert routing_label_bounds(floats)["per_id"][0]["certain_route"] == "under_route"
