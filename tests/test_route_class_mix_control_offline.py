import json

import pytest

from examples.route_class_mix_control_offline import analyze_population, make_population, run_example


@pytest.fixture
def result():
    return run_example()


def test_independent_conditional_counts(result):
    expected = ((.8, .2, .4, .4), (.1, .6, .3, .2), (.1, .2, .3, .4))
    for name, sizes in (("A", (70, 20, 10, 5)), ("B", (10, 20, 70, 5))):
        p = result["populations"][name]
        assert p["true_label_valid_denominators"] == list(sizes)
        for tier in range(3):
            assert p["conditional_predicted_given_true"][tier] == pytest.approx(expected[tier])
            for label in range(4):
                assert p["confusion_counts"][tier][label] == round(expected[tier][label] * sizes[label])
        assert p["n_total"] == 107 and p["n_valid"] == 105
        assert p["n_unknown_excluded"] == 2
        assert p["missing_label_rows"] == p["missing_prediction_rows"] == 1


def test_pooled_witness_and_existing_denominator(result):
    for name, expected in (("A", (.71, .11, .18)), ("B", (.41, .53, .06))):
        p = result["populations"][name]
        assert list(p["pooled_solvable_rates"].values()) == pytest.approx(expected)
        assert list(p["production_all_valid_rates"].values()) == pytest.approx(
            [x * 100 / 105 for x in expected] + [5 / 105])


def test_standardization_and_intervention(result):
    assert result["reference_solvable_label_weights"] == [1/3] * 3
    for name in ("A", "B"):
        rates = result["populations"][name]["standardized_solvable_rates"]
        assert list(rates.values()) == pytest.approx((17/30, .3, 2/15))
    changed = result["populations"]["B_changed"]
    assert list(changed["standardized_solvable_rates"].values()) == pytest.approx((16/30, .3, 1/6))
    assert changed["true_label_valid_denominators"] == result["populations"]["B"]["true_label_valid_denominators"]
    for row in range(3):
        for col in (0, 2, 3):
            assert changed["conditional_predicted_given_true"][row][col] == result["populations"]["B"]["conditional_predicted_given_true"][row][col]


@pytest.mark.parametrize("name", ["absent_label2", "empty"])
def test_absent_support_null(result, name):
    p = result["populations"][name]
    assert p["true_label_valid_denominators"][2] == 0
    assert all(row[2] is None for row in p["conditional_predicted_given_true"])
    assert all(x is None for x in p["standardized_solvable_rates"].values())
    assert p["per_solvable_class"][2]["exact"] is None


def test_reproducibility_and_missing_not_label3(result):
    assert run_example() == result
    json.dumps(result, allow_nan=False)
    rows = make_population("A", (7, 2, 1))
    assert all(r["review_status"] == "not_reviewed" for r in rows)
    assert len({r["id"] for r in rows}) == len(rows)
    complete = [r for r in rows if r.get("label") is not None and r.get("predicted_tier") is not None]
    a, b = analyze_population(rows), analyze_population(complete)
    assert a["confusion_counts"] == b["confusion_counts"]
    assert a["standardized_solvable_rates"] == b["standardized_solvable_rates"]
    assert a["sha256"] != b["sha256"]
