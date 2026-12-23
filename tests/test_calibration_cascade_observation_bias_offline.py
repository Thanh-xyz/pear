"""SYNTHETIC observation-selection witness; all tests prohibit networking."""
import json
import socket

import pandas as pd
import pytest

from examples.calibration_cascade_observation_bias_offline import (
    TIERS, export_control, make_fixture, run_control,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Network forbidden in synthetic offline control")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)


def test_exact_selection_witness_and_missing_preservation():
    fixture = make_fixture()
    original = fixture.copy(deep=True)
    result = run_control(fixture)
    pd.testing.assert_frame_equal(fixture, original)
    view = result["observed_slots"]
    assert view.observed_local.all()
    assert view.observed_flash.equals(fixture.correct_local.eq(0))
    assert view.observed_pro.equals(fixture.correct_local.eq(0) & fixture.correct_flash.eq(0))
    expected = {"local": (8, .25, .25, 0),
                "flash": (4, .1875, .3125, .25),
                "pro": (2, .109375, .390625, .375)}
    for tier, (n, full_brier, conditional_brier, conditional_ece) in expected.items():
        row = result["summary"].set_index("tier").loc[tier]
        assert row.n_total == 8
        assert row.n_observed == row.observed_only_n_valid == n
        assert row.n_unobserved == row.observed_only_n_skipped == 8 - n
        assert row.observation_rate == n / 8
        assert row.oracle_all_n_valid == 8
        assert row.oracle_all_brier == pytest.approx(full_brier)
        assert row.observed_only_brier == pytest.approx(conditional_brier)
        assert row.oracle_all_ece == pytest.approx(0)
        assert row.observed_only_ece == pytest.approx(conditional_ece)
        mask = view[f"observed_{tier}"]
        assert view.loc[~mask, [f"p_{tier}", f"correct_{tier}"]].isna().all().all()
        assert view.loc[mask, f"correct_{tier}"].notna().all()
        bins = result["bins"].query("tier == @tier")
        assert bins.query("scope == 'oracle_all'")["count"].sum() == 8
        assert bins.query("scope == 'observed_only'")["count"].sum() == n
        occupied = bins.query("count > 0").set_index("scope")
        assert occupied.loc["oracle_all", "abs_gap"] == pytest.approx(0)
        assert occupied.loc["observed_only", "abs_gap"] == pytest.approx(conditional_ece)


def test_full_observation_control_matches_both_metric_tables():
    result = run_control(fully_observed=True)
    for _, row in result["summary"].iterrows():
        assert row.n_unobserved == 0
        for key in ("n_valid", "n_skipped", "brier", "ece", "mce"):
            assert row[f"oracle_all_{key}"] == row[f"observed_only_{key}"]
    bins = result["bins"]
    pd.testing.assert_frame_equal(
        bins.query("scope == 'oracle_all'").drop(columns="scope").reset_index(drop=True),
        bins.query("scope == 'observed_only'").drop(columns="scope").reset_index(drop=True))


def test_permutation_control():
    baseline = run_control()
    shuffled = run_control(make_fixture().sample(frac=1, random_state=526))
    for key in ("summary", "bins", "observed_slots"):
        pd.testing.assert_frame_equal(baseline[key], shuffled[key])
    assert baseline["manifest"] == shuffled["manifest"]


def test_export_is_synthetic_and_preserves_null(tmp_path):
    result = export_control(tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["synthetic_only"] is True
    assert manifest["cost"] is manifest["usage"] is None
    assert "null" in (tmp_path / "observed_slots.csv").read_text()
    for name in ("summary", "bins", "observed_slots"):
        pd.testing.assert_frame_equal(pd.read_csv(tmp_path / f"{name}.csv"), result[name])


@pytest.mark.parametrize("column,value", [("correct_flash", None), ("correct_pro", 2),
                                          ("p_local", None), ("p_flash", 1.1)])
def test_incomplete_or_invalid_oracle_rejected(column, value):
    fixture = make_fixture()
    fixture.loc[0, column] = value
    with pytest.raises(ValueError):
        run_control(fixture)
