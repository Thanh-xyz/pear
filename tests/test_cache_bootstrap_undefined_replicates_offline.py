"""Independent denominator/schedule checks; network forbidden."""
import json
import random
import socket

import numpy as np
import pytest

from eval.cache_group_uncertainty import bootstrap_cache_groups
from examples.cache_bootstrap_undefined_replicates_offline import (
    METRICS, SCHEDULE, SEED, THETA, build_fixture, independent_reference,
    run_example, summary_frame,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("offline witness forbids network")
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)


def test_literal_schedule_matches_production_rng_contract():
    rng = random.Random(SEED)
    assert SCHEDULE == tuple(tuple(rng.randrange(3) for _ in range(3)) for _ in range(27))


@pytest.mark.parametrize("all_miss", [False, True])
def test_reference_valid_counts_and_percentiles(all_miss):
    rows = build_fixture(all_miss=all_miss)
    actual = bootstrap_cache_groups(rows, theta=THETA, n_bootstrap=27, seed=SEED)
    assert actual == bootstrap_cache_groups(rows[::-1], theta=THETA, n_bootstrap=27, seed=SEED)
    reference = independent_reference(all_miss=all_miss)
    for metric, count in zip(METRICS, (27, 27, 0 if all_miss else 23, 19)):
        defined = [v for v in reference[metric] if v is not None]
        assert actual["metrics"][metric]["n_valid_replicates"] == count == len(defined)
        if defined:
            assert actual["metrics"][metric]["ci95"] == pytest.approx(np.percentile(defined, [2.5, 97.5]))
        else:
            assert actual["metrics"][metric] == dict(point_estimate=None, ci95=None, n_valid_replicates=0)


def test_table_denominators_none_and_zero_fill_witness():
    result = run_example()
    assert result["source"] == "synthetic" and result["review_status"] == "not_reviewed"
    assert len(result["fixture_schedule_sha256"]) == 64
    assert result == run_example()
    json.dumps(result, allow_nan=False)
    frame = summary_frame(result).set_index(["scenario", "metric"])
    precision = frame.loc[("sparse_hit", "correct_hit_precision")]
    assert precision.point_denominator == 1 and precision.point_estimate == 1
    assert precision.conditional_ci95 == [1., 1.]
    assert precision.zero_filled_ci95 == [0., 1.]
    assert precision.undefined_fraction == pytest.approx(4 / 27)
    negative = frame.loc[("sparse_hit", "evaluator_false_hit_rate")]
    assert negative.point_denominator == 1 and negative.n_valid_replicates == 19
    assert negative.undefined_fraction == pytest.approx(8 / 27)
    all_miss = frame.loc[("all_miss", "correct_hit_precision")]
    assert all_miss.point_estimate is None and all_miss.conditional_ci95 is None
    assert all_miss.n_valid_replicates == 0 and all_miss.point_denominator == 0


def test_plot_has_counts_units_and_zero_origin():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from examples.cache_bootstrap_undefined_replicates_offline import plot_validity
    fig = plot_validity(run_example())
    for ax in fig.axes:
        assert ax.get_xlim() == (0, 27)
        assert "count" in ax.get_xlabel() and "unitless" in ax.get_ylabel()
        assert ax.get_legend() is not None
    plt.close(fig)
