import pandas as pd
import pytest

from src.metrics import (accuracy, total_cost, latency_p50, latency_p95,
                         pgr, apgr, cpt, bootstrap_ci, summarize_observations)


def curve():
    return pd.DataFrame({"strong_call_share": [0, .5, 1], "accuracy": [.5, .8, .9]})


def test_accuracy_uses_only_observed_boolean_denominator():
    assert accuracy([True, False, None, pd.NA, True]) == pytest.approx(2/3)
    assert accuracy([None, pd.NA]) is None
    assert accuracy([]) is None


@pytest.mark.parametrize("value", [0, 1, "false", .5])
def test_non_boolean_correctness_is_not_silently_coerced(value):
    with pytest.raises(ValueError): accuracy([value])


def test_total_cost_unknown_is_not_zero_or_known_subtotal():
    assert total_cost([0, .1, .2]) == pytest.approx(.3)
    assert total_cost([.1, None]) is None
    assert total_cost([None]) is None
    assert total_cost([]) is None


@pytest.mark.parametrize("values", [[-1], [float("inf")], [True], ["1"]])
def test_invalid_cost_or_latency_rejected(values):
    with pytest.raises(ValueError): total_cost(values)
    with pytest.raises(ValueError): latency_p50(values)


def test_latency_quantiles_hand_calculation_and_missing():
    assert latency_p50([1, 2, None, 3, 4]) == 2.5
    assert latency_p95([1, 2, None, 3, 4]) == pytest.approx(3.85)
    assert latency_p95([None]) is None


def test_pgr_normalization_is_not_clipped_or_absolute_accuracy():
    assert pgr(.7, .5, .9) == pytest.approx(.5)
    assert pgr(1, .5, .9) == pytest.approx(1.25)
    assert pgr(.4, .5, .9) == pytest.approx(-.25)


@pytest.mark.parametrize("weak,strong", [(.5,.5), (.9,.5), (None,.9)])
def test_undefined_reference_gap_is_not_reported_as_zero(weak, strong):
    assert pgr(.6, weak, strong) is None
    assert apgr(curve(), weak, strong) is None
    assert cpt(curve(), .5, weak, strong) is None


def test_apgr_trapezoids_on_hand_computed_curve():
    assert apgr(curve().iloc[::-1], .5, .9) == pytest.approx(.625)
    assert apgr([dict(strong_call_share=0, accuracy=.5),
                 dict(strong_call_share=1, accuracy=.9)], .5, .9) == pytest.approx(.5)


@pytest.mark.parametrize("rows", [[],
    [dict(strong_call_share=.2, accuracy=.5),dict(strong_call_share=1,accuracy=.9)],
    [dict(strong_call_share=0,accuracy=.5),dict(strong_call_share=0,accuracy=.5),dict(strong_call_share=1,accuracy=.9)],
    [dict(strong_call_share=0,accuracy=.6),dict(strong_call_share=1,accuracy=.9)],
    [dict(strong_call_share=-.1,accuracy=.5),dict(strong_call_share=1,accuracy=.9)]])
def test_apgr_refuses_missing_domain_duplicate_shares_or_wrong_endpoints(rows):
    with pytest.raises(ValueError): apgr(rows, .5, .9)


def test_cpt_is_minimum_observed_share_not_interpolation():
    rows=[dict(strong_call_share=0,accuracy=.5),dict(strong_call_share=.2,accuracy=.9),
          dict(strong_call_share=.5,accuracy=.6),dict(strong_call_share=1,accuracy=.9)]
    assert cpt(rows, .5, .5, .9) == .2  # linear interpolation would invent .1
    assert cpt(rows, .8, .5, .9) == .2
    assert cpt([dict(strong_call_share=.2,accuracy=.6)], .8, .5, .9) is None


def test_cpt_float_boundary_and_fraction_units():
    assert cpt([dict(strong_call_share=.5,accuracy=.7)], .5, .5, .9) == .5
    with pytest.raises(ValueError): cpt(curve(), 80, .5, .9)


def test_bootstrap_seed_scope_and_hand_constant_interval():
    result = bootstrap_ci([.2, .2, None, .2], n=100, seed=17)
    assert result["estimate"] == pytest.approx(.2)
    assert result["lower"] == pytest.approx(.2)
    assert result["upper"] == pytest.approx(.2)
    assert (result["n"],result["n_missing"],result["resamples_performed"]) == (3,1,100)
    assert bootstrap_ci([1,2,3,4], n=50, seed=42) == bootstrap_ci([1,2,3,4], n=50, seed=42)


def test_bootstrap_empty_has_no_invented_interval():
    result=bootstrap_ci([None], n=10)
    assert result["estimate"] is None and result["lower"] is None and result["upper"] is None
    assert result["resamples_performed"] == 0


def test_summary_keeps_coverage_and_unknown_total_separate():
    result=summarize_observations(pd.DataFrame({"correct":[True,False,None],
                                 "cost_usd":[.1,None,0],"latency_s":[1,3,None]}))
    assert result["rows"] == 3 and result["correct_observed"] == 2
    assert result["accuracy"] == .5
    assert result["cost_usd"] is None and result["known_cost_subtotal_usd"] == .1
    assert result["cost_missing"] == 1 and result["latency_missing"] == 1
    assert result["latency_p50_s"] == 2
