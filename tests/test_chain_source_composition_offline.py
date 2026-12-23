"""Offline denominator and composition checks, independent of comparator internals."""
from copy import deepcopy
import json
import socket

import pytest

from examples.chain_source_composition_offline import analyze, fixed_fixture, identity, run_example


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("network forbidden")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


def test_independent_counts_and_reversal():
    fixture = fixed_fixture()
    before = deepcopy(fixture)
    result = analyze(**fixture)
    assert fixture == before
    for key in ("records", "manifest"):
        fixture[key].reverse()
    assert analyze(**fixture) == result
    for source, report in [(None, result["overall"]), *result["by_source"].items()]:
        rows = [r for r in fixture["records"] if source is None or r["source"] == source]
        left = {identity(r): r for r in rows if r["config"] == "C0"}
        right = {identity(r): r for r in rows if r["config"] == "C2"}
        keys = left.keys() & right.keys()
        errors = [k for k in keys if left[k].get("error") or right[k].get("error")]
        valid = [k for k in keys if k not in errors
                 and type(left[k].get("correct")) is bool
                 and type(right[k].get("correct")) is bool]
        assert report["n_left"] == len(left)
        assert report["n_right"] == len(right)
        assert report["n_matched"] == len(keys)
        assert report["n_error"] == len(errors)
        assert report["n_pair_graded"] == len(valid)
        assert report["n_unknown"] == len(keys) - len(errors) - len(valid)
        assert report["left_match_coverage"] == len(keys) / len(left)
        assert report["right_match_coverage"] == len(keys) / len(right)
        assert report["delta_accuracy"] == pytest.approx(sum(
            int(right[k]["correct"]) - int(left[k]["correct"]) for k in valid) / len(valid))
    overall = result["overall"]
    assert (overall["n_left"], overall["n_right"], overall["n_matched"],
            overall["n_pair_graded"], overall["n_error"], overall["n_unknown"]) == (14, 14, 6, 4, 1, 1)
    assert result["common_scope"]["n_left"] == 6
    assert result["common_scope"]["pairs"] == overall["pairs"]
    assert overall["delta_accuracy"] == .25
    assert result["weighted_delta"] == .625
    assert result["naive_warning"]["right_minus_left"] == pytest.approx(-7 / 12)
    assert result["naive_warning"]["not_an_official_metric"] is True
    easy = result["by_source"]["easy"]["coverage"]
    assert easy == dict(n_manifest=11, left_observed=11, right_observed=3,
                        left_observed_fraction=1, right_observed_fraction=3/11,
                        left_graded_pair_fraction=2/11, right_graded_pair_fraction=2/3)
    assert overall["telemetry"]["cost_usd"]["mean_delta"] is None
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("side", [None, "C0", "C2"])
def test_missing_entire_source_no_renormalization(side):
    fixture = fixed_fixture()
    fixture["records"] = [r for r in fixture["records"]
                          if r["source"] != "hard" or (side is not None and r["config"] != side)]
    result = analyze(**fixture)
    hard = result["by_source"]["hard"]
    assert hard["n_pair_graded"] == 0
    assert hard["delta_accuracy"] is None
    assert result["weighted_delta"] is None
    assert result["missing_weighted_sources"] == ["hard"]
    assert hard["coverage"]["n_manifest"] == 11


@pytest.mark.parametrize("case", ["absent", "missing_id", "conflict", "row_conflict"])
def test_manifest_rejections(case):
    fixture = fixed_fixture()
    if case == "absent":
        fixture["manifest"] = []
    elif case == "missing_id":
        fixture["manifest"].pop(0)
    elif case == "conflict":
        fixture["manifest"].append(dict(fixture["manifest"][0], source="hard"))
    else:
        fixture["records"][0]["source"] = "hard"
    with pytest.raises(ValueError, match="source"):
        analyze(**fixture)


@pytest.mark.parametrize("weights", [{"easy": 1.}, {"easy": .5, "hard": .4},
    {"easy": float("nan"), "hard": .25}, {"easy": True, "hard": .25}])
def test_invalid_weights(weights):
    fixture = fixed_fixture()
    fixture["source_weights"] = weights
    with pytest.raises(ValueError, match="weights"):
        analyze(**fixture)


def test_aliases_empty_and_public_validation():
    fixture = fixed_fixture()
    for row in fixture["records"]:
        row["tutor_mode"] = row.pop("mode")
    assert analyze(**fixture) == run_example()
    fixture["records"] = []
    result = analyze(**fixture)
    assert result["weighted_delta"] is None
    assert result["naive_warning"]["right_minus_left"] is None
    fixture = fixed_fixture()
    fixture["records"].append(deepcopy(fixture["records"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        analyze(**fixture)
