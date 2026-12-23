"""Synthetic-only reference checks for paired group bootstrap."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from eval.benchmark_paired import compare_paired_benchmarks as compare


def fixture():
    left = [{"id": str(i), "group": g, "correct": False, "cost_usd": 10 + i}
            for i, g in enumerate(["a", "a", "a", "b"])]
    right = [dict(row, correct=(row["group"] == "a"),
                  cost_usd=row["cost_usd"] + (2 if row["group"] == "a" else -2)) for row in left]
    return left, right


def test_reference_unequal_clusters_pairing_seed_and_row_order():
    left, right = fixture()
    result = compare(left, right, n_bootstrap=73, seed=17)
    assert result == compare(pd.DataFrame(left[::-1]), right[1:] + right[:1], n_bootstrap=73, seed=17)
    assert result["accuracy"]["delta"] == .75
    assert result["cost"]["delta"] == 1
    rng = np.random.default_rng(17)
    acc, cost = [], []
    for _ in range(73):
        # Independent reference: explicitly duplicate all paired rows of drawn groups.
        chosen = rng.choice(["a", "b"], size=2, replace=True)
        pairs = [(l, r) for g in chosen for l, r in zip(left, right) if l["group"] == g]
        acc.append(np.mean([r["correct"] - l["correct"] for l, r in pairs]))
        cost.append(np.mean([r["cost_usd"] - l["cost_usd"] for l, r in pairs]))
    for key, samples in (("accuracy", acc), ("cost", cost)):
        assert [result[key]["ci95_low"], result[key]["ci95_high"]] == pytest.approx(np.quantile(samples, [.025, .975]))
    # Row bootstrap is not the cluster bootstrap: its lower bound differs here.
    rng = np.random.default_rng(17)
    iid = [np.mean(rng.choice([1, 1, 1, 0], size=4)) for _ in range(73)]
    assert np.quantile(iid, .025) != result["accuracy"]["ci95_low"]


def test_identical_and_swapped():
    left, right = fixture()
    for metric in ("accuracy", "cost"):
        same = compare(left, left, n_bootstrap=32)[metric]
        assert same["delta"] == same["ci95_low"] == same["ci95_high"] == 0
        a, b = compare(left, right, n_bootstrap=32)[metric], compare(right, left, n_bootstrap=32)[metric]
        assert a["delta"] == -b["delta"]
        assert a["ci95_low"] == -b["ci95_high"]


def test_coverage_unknown_error_and_manifest():
    left, right = fixture()
    left[0]["correct"] = pd.NA
    right[1]["error"] = "timeout"
    right[2]["answer_text"] = " "
    left[3]["cost_usd"] = np.nan
    right.append({"id": "right-only", "group": "c"})
    left.append({"id": "left-only", "group": "d"})
    result = compare(left, right, n_bootstrap=32)
    assert (result["n_left"], result["n_right"], result["n_paired"], result["n_groups"]) == (5, 5, 4, 2)
    assert result["n_left_only"] == result["n_right_only"] == 1
    assert result["accuracy"]["n_eligible_pairs"] == 1
    assert result["accuracy"]["delta"] == 0  # actual known false/false pair
    assert result["accuracy"]["coverage_of_paired"] == .25
    assert result["accuracy"]["coverage_of_union"] == 1 / 6
    assert result["cost"]["n_eligible_pairs"] == 3
    assert result["cost"]["delta"] == 2  # error spend remains valid
    assert result["manifest"][0] == {"id": "0", "group": "a"}
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("rows", [[], [{"id": "001", "group": "a"}]])
def test_empty_unknown(rows):
    result = compare(rows, rows, n_bootstrap=8)
    for key in ("accuracy", "cost"):
        assert result[key]["delta"] is result[key]["ci95_low"] is result[key]["ci95_high"] is None
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("change", [{"id": 1}, {"id": ""}, {"group": None}, {"group": ""},
                                    {"correct": 1}, {"correct": "false"}, {"cost_usd": True},
                                    {"cost_usd": -1}, {"cost_usd": np.inf}, {"cost_usd": "unknown"}])
def test_invalid_even_unmatched(change):
    row = dict({"id": "x", "group": "g"}, **change)
    with pytest.raises(ValueError):
        compare([row], [])


def test_duplicate_and_group_conflict_both_sides():
    left, right = fixture()
    for a, b in ((left + left[:1], right), (left, right + right[:1])):
        with pytest.raises(ValueError, match="duplicate"):
            compare(a, b)
    right[0]["group"] = "other"
    with pytest.raises(ValueError, match="conflicting"):
        compare(left, right)


@pytest.mark.parametrize("kwargs", [{"n_bootstrap": 0}, {"n_bootstrap": True}, {"seed": -1}, {"seed": True}])
def test_invalid_options_even_empty(kwargs):
    with pytest.raises(ValueError):
        compare([], [], **kwargs)


def test_synthetic_example_in_temporary_directory(tmp_path):
    root = Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable, str(root / "examples/benchmark_paired_offline.py"),
                    "--output-dir", str(tmp_path)], cwd=tmp_path, check=True)
    result = json.loads((tmp_path / "comparison.json").read_text())
    assert "not a real benchmark" in result["warning"]
    assert result["n_paired"] == 4
    assert result["accuracy"]["delta"] == .5
    assert result["cost"]["delta"] == -.01
    assert json.loads((tmp_path / "manifest.json").read_text()) == result["manifest"]
