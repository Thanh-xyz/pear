"""Synthetic numerical witnesses; deny external network during computation."""
import socket
from copy import deepcopy

import pytest

from notebooks.tutor_rubric_dimension_cancellation_view import (
    CRITERIA, analyze_fixture, build_fixture, plot_differences, run_experiment,
)


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Network forbidden in AP494")
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)


def test_arithmetic_and_identity():
    result = run_experiment()
    cells, means = result["cells"], result["means"]
    assert len(cells) == 72 and len(means) == 18
    assert cells.id.nunique() == 6
    assert cells.source.nunique() == cells["mode"].nunique() == 1
    assert set(cells.review_status) == {"not_reviewed"}
    assert cells.groupby("id").payload_hash.nunique().eq(1).all()
    assert all(type(x) is int and 1 <= x <= 5 for x in cells.side_a.tolist() + cells.side_b.tolist())
    assert means.sum_a.eq(means.sum_b).all() and means.sum_delta.eq(0).all()
    assert means.mean_a.eq(means.mean_b).all()
    assert means.groupby("id").mean_b.nunique().eq(1).all()
    assert result["aggregate"].mae.eq(0).all()
    assert result["aggregate"].exact_agreement.eq(1).all()
    assert result["aggregate"].pearson.eq(1).all()


def test_dimension_metrics_and_unknown_correlations():
    r = run_experiment()
    m = r["metrics"].set_index(["schedule", "criterion"])
    for c, sign in ((CRITERIA[0], 1), (CRITERIA[2], -1)):
        assert m.loc[("aligned", c), "mae"] == 0
        for schedule, direction in (("cancel_forward", sign), ("cancel_reverse", -sign)):
            row = m.loc[(schedule, c)]
            assert row.mae == 1 and row.signed_difference == direction
            assert row.exact_agreement == 0 and row.n_pairs == 6
            assert row.pearson == row.spearman == 1
    for c in (CRITERIA[1], CRITERIA[3]):
        for arm in r["agreements"].values():
            assert arm["by_criterion"][c]["pearson"] is None
            assert arm["by_criterion"][c]["spearman"] is None


@pytest.mark.parametrize("mutation", ["source", "mode", "duplicate", "float", "bool", "range"])
def test_invalid_fixture_rejected(mutation):
    rows = build_fixture()
    if mutation in ("source", "mode"):
        rows[0][mutation] = "other"
    elif mutation == "duplicate":
        rows[0]["id"] = rows[1]["id"]
    else:
        rows[0]["scores"][CRITERIA[0]] = {"float": 2.0, "bool": True, "range": 0}[mutation]
    with pytest.raises(ValueError):
        analyze_fixture(rows)


def test_determinism_nonmutation_and_plot():
    rows = build_fixture()
    before = deepcopy(rows)
    result = analyze_fixture(rows)
    assert rows == before
    assert result["fixture_sha256"] == run_experiment()["fixture_sha256"]
    fig = plot_differences(result)
    assert len(fig.axes) == 2
    assert all(ax.get_xlabel() and ax.get_ylabel() and ax.get_legend() for ax in fig.axes)
    import matplotlib.pyplot as plt
    plt.close(fig)
