"""Independent finite-choice checks of the one-cluster inference limitation."""
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import numpy as np
import pytest

from eval.benchmark_paired import compare_paired_benchmarks
from examples.benchmark_cluster_degeneracy_offline import (
    exhaustive_reference, make_fixture, run_example,
)


def test_identical_ids_outcomes_only_synthetic_group_assumption_changes():
    one_l, one_r = make_fixture()
    many_l, many_r = make_fixture(multiple_groups=True)
    for a, b in ((one_l, many_l), (one_r, many_r)):
        assert a.drop(columns="group").equals(b.drop(columns="group"))
    result = run_example()["scenarios"]
    for metric, delta, bounds in (("accuracy", .5, [0, 1]),
                                   ("cost", 0, [-.125, .125])):
        single = result["one_group"]["comparison"][metric]
        multi = result["two_assumed_independent_groups"]["comparison"][metric]
        assert single["n_eligible_pairs"] == multi["n_eligible_pairs"] == 4
        assert single["n_eligible_groups"] == 1
        assert multi["n_eligible_groups"] == 2
        assert single["delta"] == multi["delta"] == delta
        assert single["ci95_low"] == single["ci95_high"] == delta
        assert [multi["ci95_low"], multi["ci95_high"]] == bounds
        assert multi["estimand"] == single["estimand"]
        reference = result["two_assumed_independent_groups"]["reference"][metric]
        assert reference["distribution_ci95"] == bounds


@pytest.mark.parametrize("multiple", [False, True])
def test_all_ordered_group_choices_against_production_percentile(multiple):
    left, right = make_fixture(multiple_groups=multiple)
    reference = exhaustive_reference(left, right)
    groups = sorted(left.group.unique())
    choices = list(product(range(len(groups)), repeat=len(groups)))

    class ExhaustiveRng:
        def __init__(self):
            self.choices = iter(choices)

        def integers(self, low, high, size):
            assert low == 0 and high == size == len(groups)
            return np.array(next(self.choices))

    # Replace sampling only: exercise production row aggregation and np.quantile
    # with every ordered group choice, not a seeded copy of its RNG algorithm.
    with patch("eval.benchmark_paired.np.random.default_rng", side_effect=lambda seed: ExhaustiveRng()):
        actual = compare_paired_benchmarks(left, right, n_bootstrap=len(choices), seed=329)
    assert len(reference["group_choices"]) == len(groups) ** len(groups)
    for metric in ("accuracy", "cost"):
        assert actual[metric]["delta"] == reference[metric]["delta"]
        assert [actual[metric]["ci95_low"], actual[metric]["ci95_high"]] == pytest.approx(
            reference[metric]["linear_ci95"])
    if multiple:
        assert reference["accuracy"]["draws"] == [1, .5, .5, 0]
        assert reference["cost"]["draws"] == [.125, 0, 0, -.125]
        assert reference["accuracy"]["linear_ci95"] == pytest.approx([.0375, .9625])


def test_more_distinct_ids_do_not_add_independent_groups():
    rows = run_example()["scenarios"]
    small = rows["one_group"]["comparison"]
    large = rows["more_ids_same_one_group"]["comparison"]
    assert small["n_paired"] == 4 and large["n_paired"] == 80
    assert len({r["id"] for r in large["manifest"]}) == 80
    for metric in ("accuracy", "cost"):
        assert small[metric]["n_eligible_groups"] == large[metric]["n_eligible_groups"] == 1
        for field in ("delta", "ci95_low", "ci95_high"):
            assert small[metric][field] == large[metric][field]


def test_cli_is_portable_and_displays_counts_and_warning(tmp_path):
    script = Path(__file__).resolve().parents[1] / "examples/benchmark_cluster_degeneracy_offline.py"
    completed = subprocess.run([sys.executable, str(script), "--output-dir", str(tmp_path)],
                               cwd=tmp_path, check=True, capture_output=True, text=True)
    assert "not population certainty" in completed.stdout
    assert "n_eligible_pairs=80 n_eligible_groups=1" in completed.stdout
    assert "n_eligible_pairs=4 n_eligible_groups=2" in completed.stdout
    result = json.loads((tmp_path / "comparison.json").read_text())
    assert len(result["scenarios"]) == 3
    assert "not inferred" in result["warning"]
    json.dumps(result, allow_nan=False)
