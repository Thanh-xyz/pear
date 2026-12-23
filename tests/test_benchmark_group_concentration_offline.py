"""Offline finite-distribution oracle, whole-group and metamorphic checks."""
from itertools import product
import json
import socket
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from eval.benchmark_paired import compare_paired_benchmarks as compare
from examples.benchmark_group_concentration_offline import (
    SIZES, describe_sizes, main, make_fixture, offline_guard, run_example,
)


@pytest.fixture(autouse=True)
def no_network_or_dataset():
    with offline_guard():
        yield


@pytest.mark.parametrize("name", SIZES)
def test_all_27_draws_against_independent_ratio_oracle_and_production(name):
    left, right = make_fixture(name)
    from examples.benchmark_cluster_degeneracy_offline import exhaustive_reference
    reference = exhaustive_reference(left, right)
    groups = sorted(left.group.unique())
    # Independent oracle uses locked group totals, not the pandas row-concat code.
    sizes = dict(zip(("gain", "neutral", "loss"), SIZES[name]))
    delta = {"gain": 1, "neutral": 0, "loss": -1}
    choices = list(product(groups, repeat=3))
    oracle = [sum(sizes[g] * delta[g] for g in choice)
              / sum(sizes[g] for g in choice) for choice in choices]
    assert len(choices) == 27
    assert reference["group_choices"] == [list(c) for c in choices]
    assert reference["accuracy"]["draws"] == pytest.approx(oracle)
    assert reference["cost"]["draws"] == pytest.approx(np.array(oracle) / 8)

    class AllChoices:
        def __init__(self):
            self.draws = iter(product(range(3), repeat=3))

        def integers(self, low, high, size):
            assert (low, high, size) == (0, 3, 3)
            return np.array(next(self.draws))

    # Sampling injection only; production estimator/quantile implementation unchanged.
    with patch("eval.benchmark_paired.np.random.default_rng", side_effect=lambda seed: AllChoices()):
        actual = compare(left, right, n_bootstrap=27, seed=340)
    for metric, factor in (("accuracy", 1), ("cost", .125)):
        expected = np.array(oracle) * factor
        assert actual[metric]["delta"] == pytest.approx(reference[metric]["delta"])
        assert [actual[metric]["ci95_low"], actual[metric]["ci95_high"]] == pytest.approx(
            np.quantile(expected, [.025, .975]))
        assert reference[metric]["distribution_ci95"] == [-factor, factor]
    # Selecting a large group once and a small group twice is NOT equal-group weighting.
    if name != "balanced":
        index = choices.index(("gain", "neutral", "neutral"))
        assert oracle[index] != pytest.approx(1 / 3)


def test_counts_locked_schedule_point_shift_and_percentile_limitation():
    result = run_example()
    scenarios = result["scenarios"]
    for name, sizes in SIZES.items():
        row = scenarios[name]
        assert row["sizes"]["n_group"] == 3
        assert row["sizes"]["n_ID"] == sum(sizes)
        assert row["sizes"]["size_concentration_hhi"] == pytest.approx(
            sum((n / sum(sizes)) ** 2 for n in sizes))
        assert row["sizes"]["largest_group_share"] == max(sizes) / sum(sizes)
        left, right = make_fixture(name)
        for g, expected in result["schedule"].items():
            mask = left.group == g
            assert set(right.loc[mask, "correct"].astype(int) - left.loc[mask, "correct"].astype(int)) == {expected["delta_accuracy"]}
            assert set(right.loc[mask, "cost_usd"] - left.loc[mask, "cost_usd"]) == {expected["delta_cost_usd"]}
        for metric in ("accuracy", "cost"):
            actual, ref = row["comparison"][metric], row["reference"][metric]
            assert actual["n_eligible_groups"] == 3
            assert actual["n_eligible_pairs"] == sum(sizes)
            # Extremes each have probability 1/27 > .025, so these endpoints
            # remain unchanged despite different interior probability masses.
            assert [actual["ci95_low"], actual["ci95_high"]] == ref["distribution_ci95"]
    balanced, concentrated = (scenarios[k] for k in ("balanced", "concentrated"))
    assert balanced["comparison"]["accuracy"]["delta"] == 0
    assert concentrated["comparison"]["accuracy"]["delta"] == .5
    assert concentrated["comparison"]["cost"]["delta"] == .0625
    assert balanced["reference"]["accuracy"]["resampling_sd"] != concentrated["reference"]["accuracy"]["resampling_sd"]
    assert "not a proven" in result["warning"]


@pytest.mark.parametrize("name", SIZES)
def test_row_order_and_arbitrary_group_rename(name):
    from examples.benchmark_cluster_degeneracy_offline import exhaustive_reference
    left, right = make_fixture(name)
    perm_l, perm_r = left.sample(frac=1, random_state=7), right.iloc[::-1]
    assert compare(left, right, n_bootstrap=64) == compare(perm_l, perm_r, n_bootstrap=64)
    renamed_l, renamed_r = left.copy(), right.copy()
    # Reverse canonical order: exact law invariant, NOT same finite seeded draws.
    mapping = {"gain": "z", "neutral": "a", "loss": "m"}
    renamed_l["group"] = renamed_l.group.map(mapping)
    renamed_r["group"] = renamed_r.group.map(mapping)
    before, after = exhaustive_reference(left, right), exhaustive_reference(renamed_l, renamed_r)
    for metric in ("accuracy", "cost"):
        assert sorted(before[metric]["draws"]) == pytest.approx(sorted(after[metric]["draws"]))
        assert before[metric]["delta"] == pytest.approx(after[metric]["delta"])
        assert before[metric]["linear_ci95"] == pytest.approx(after[metric]["linear_ci95"])


def test_adding_ids_does_not_add_groups_and_cli_is_portable(tmp_path, monkeypatch, capsys):
    left, _ = make_fixture("concentrated")
    extended, _ = make_fixture("more_ids_same_groups")
    assert set(left.id) < set(extended.id)
    assert left.id.nunique() == 12 and extended.id.nunique() == 20
    assert describe_sizes(left)["n_group"] == describe_sizes(extended)["n_group"] == 3
    monkeypatch.chdir(tmp_path)
    main(["--output-dir", str(tmp_path / "output")])
    text = capsys.readouterr().out
    assert '"n_ID": 20' in text and '"n_group": 3' in text
    result = json.loads((tmp_path / "output/comparison.json").read_text())
    assert len(result["scenarios"]) == 3
    json.dumps(result, allow_nan=False)


def test_guards_reject_network_and_dataset_read():
    with pytest.raises(AssertionError, match="forbidden"):
        socket.create_connection(("example.invalid", 80))
    with pytest.raises(AssertionError, match="forbidden"):
        pd.read_csv("test-set-must-not-be-read.csv")
    with pytest.raises(ValueError, match="unknown"):
        make_fixture("heldout")
