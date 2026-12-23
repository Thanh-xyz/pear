"""Synthetic-only tests of the explicit-unit adapter."""

import json
from pathlib import Path

import pytest

from scripts import check_report_metric_units as units


def document(a=0.2, au="s", b=200, bu="ms", dimension="duration"):
    return {"metrics": {"synthetic.mean": dimension}, "comparisons": [{
        "left": {"metric": "synthetic.mean", "value": a, "unit": au},
        "right": {"metric": "synthetic.mean", "value": b, "unit": bu},
    }]}


@pytest.mark.parametrize("a,au,b,bu,dimension", [
    (0.2, "s", 200, "ms", "duration"),
    (0.95, "fraction", 95, "percent", "ratio"),
    (0.002, "USD/request", 2, "USD_per_1000_requests", "cost_per_request"),
    (0.002, "USD/request", 2, "USD/1000 requests", "cost_per_request"),
    ("**0,95**", "fraction", "`95`", "percent", "ratio"),
    ("2e-1", "s", 200, "ms", "duration"),
    (0, "s", 0, "ms", "duration"),
])
def test_equivalent_both_directions(a, au, b, bu, dimension):
    for args in [(a, au, b, bu), (b, bu, a, au)]:
        assert units.check_metric_units(document(*args, dimension))["overall_status"] == "PASS"


@pytest.mark.parametrize("args", [
    (0.95, "fraction", 0.95, "percent", "ratio"),
    (0.002, "USD/request", 0.002, "USD_per_1000_requests", "cost_per_request"),
    (0.2, "s", 0.2, "ms", "duration"),
    (0.2, "s", 20000, "ms", "duration"),
])
def test_scale_errors(args):
    assert units.check_metric_units(document(*args))["overall_status"] == "FAIL"


@pytest.mark.parametrize("au,bu,dimension,factor", [
    ("s", "ms", "duration", 1000),
    ("fraction", "percent", "ratio", 100),
    ("USD/request", "USD_per_1000_requests", "cost_per_request", 1000),
])
@pytest.mark.parametrize("value", [1e-13, 1e-20])
def test_near_zero_scale_errors_and_equivalence(au, bu, dimension, factor, value):
    # Same numeral under different units is NOT the same quantity, even when
    # both canonical numbers are smaller than the old absolute tolerance.
    for left_unit, right_unit in [(au, bu), (bu, au)]:
        result = units.check_metric_units(document(
            value, left_unit, value, right_unit, dimension))
        assert result["overall_status"] == "FAIL"
        assert result["outcomes"][0]["reason"] == "value_mismatch"
    for args in [(value, au, value * factor, bu),
                 (value * factor, bu, value, au)]:
        assert units.check_metric_units(document(*args, dimension))["overall_status"] == "PASS"
    assert units.check_metric_units(document(
        0, au, value, bu, dimension))["overall_status"] == "FAIL"


@pytest.mark.parametrize("unit,dimension", [
    ("ms", "duration"),
    ("percent", "ratio"),
    ("USD_per_1000_requests", "cost_per_request"),
])
@pytest.mark.parametrize("left,right", [
    (1e-321, 0), (1e-321, 1e-323),
    (1e-323, 0), (-1e-323, 0),
])
def test_subnormal_canonical_underflow(unit, dimension, left, right):
    for a, b in [(left, right), (right, left)]:
        result = units.check_metric_units(document(a, unit, b, unit, dimension))
        assert result["overall_status"] == "FAIL"
        outcome = result["outcomes"][0]
        # 1e-321 percent still has a representable canonical value, unlike
        # 1e-321 ms. Only an actual collapse to zero is an underflow error.
        scale = 0.01 if unit == "percent" else 0.001
        has_underflow = any(value != 0 and value * scale == 0 for value in (a, b))
        if has_underflow:
            assert "canonical_underflow" in outcome["reason"]
        else:
            assert outcome["reason"] == "value_mismatch"
        # Lost values must not be exposed as successfully canonicalized zeros.
        for value, key in [(a, "left_canonical"), (b, "right_canonical")]:
            if value != 0 and value * scale == 0:
                assert outcome[key] is None
            else:
                assert outcome[key] == value * scale
        json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"),
    "NaN", "Inf", "-Infinity", "1e999", True, [], {}, "200ms", "95%", "$0.2", "0.2s"])
def test_invalid_values(value):
    result = units.check_metric_units(document(a=value))
    assert result["overall_status"] == "FAIL"
    assert result["outcomes"][0]["left_canonical"] is None
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("value", [None, "PENDING", "[PENDING_TEST_RESULT]", "TODO", "unknown", ""])
def test_pending_not_zero(value):
    result = units.check_metric_units(document(a=value))
    assert result["overall_status"] == "unresolved"
    assert result["outcomes"][0]["left_canonical"] is None


@pytest.mark.parametrize("unit", [None, "", "seconds", "USD/token", []])
def test_unknown_unit(unit):
    assert units.check_metric_units(document(au=unit))["overall_status"] == "unresolved"


def test_missing_fields_and_unknown_metric():
    for field in ["metric", "value", "unit"]:
        data = document()
        del data["comparisons"][0]["left"][field]
        assert units.check_metric_units(data)["overall_status"] == "unresolved"
    data = document()
    data["comparisons"][0]["left"]["metric"] = "not_registered"
    assert units.check_metric_units(data)["overall_status"] == "unresolved"


def test_dimensions_and_identity():
    assert units.check_metric_units(document(bu="percent"))["overall_status"] == "FAIL"
    data = document()
    data["metrics"]["synthetic.p95"] = "duration"
    data["comparisons"][0]["right"]["metric"] = "synthetic.p95"
    assert units.check_metric_units(data)["outcomes"][0]["reason"] == "metric_identity_mismatch"


@pytest.mark.parametrize("tol", [-1, float("nan"), float("inf"), True, "0.1"])
def test_invalid_tolerance(tol):
    with pytest.raises(ValueError):
        units.check_metric_units(document(), abs_tol=tol)


@pytest.mark.parametrize("data", [None, [], {}, {"metrics": {}, "comparisons": {}},
    {"metrics": {"m": "unknown"}, "comparisons": []}])
def test_invalid_document(data):
    with pytest.raises(ValueError):
        units.check_metric_units(data)


def test_empty_and_malformed_pairs():
    data = document()
    data["comparisons"] = []
    assert units.check_metric_units(data)["overall_status"] == "unresolved"
    data["comparisons"] = [None, {"left": []}]
    assert units.check_metric_units(data)["counts"]["FAIL"] == 2


def test_reuses_existing_parser(monkeypatch):
    seen = []
    original = units.parse_markdown_number
    def spy(value):
        seen.append(value)
        return original(value)
    monkeypatch.setattr(units, "parse_markdown_number", spy)
    assert units.check_metric_units(document())["overall_status"] == "PASS"
    assert seen == ["0.2", "200"]


def test_fixture_cli_and_exit_codes(tmp_path, capsys):
    fixture = Path(__file__).resolve().parents[1] / "examples/report_metric_units_offline.json"
    assert units.main([str(fixture)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["counts"] == {"PASS": 3, "FAIL": 0, "unresolved": 0}
    target = tmp_path / "input.json"
    for data, code in [(document(b=0.2), 1), (document(a="PENDING"), 1), ({}, 2)]:
        target.write_text(json.dumps(data))
        assert units.main([str(target)]) == code
        capsys.readouterr()
