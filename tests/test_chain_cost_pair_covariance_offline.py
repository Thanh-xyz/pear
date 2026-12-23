"""Deterministic algebra, marginal and identity controls, with no live clients."""
import json

import pandas as pd
import pytest

from examples.chain_cost_pair_covariance_offline import analyze_panel, fixed_fixture, run_example


def test_marginals_mean_and_manifest_are_preserved():
    panels = list(fixed_fixture().values())
    assert panels[0]["group_manifest"] == panels[1]["group_manifest"]
    for config in ("C2", "C2-mix"):
        costs = [sorted(r["cost_usd"] for r in panel["records"] if r["config"] == config)
                 for panel in panels]
        assert costs[0] == costs[1] == sorted(list(range(1, 9)) * 2)
    for panel in panels:
        frame = pd.DataFrame(panel["records"])
        assert frame.groupby("config")["cost_usd"].mean().tolist() == [4.5, 4.5]
        assert all(r["correct"] is None and "label" not in r for r in panel["records"])
        assert len({r["id"] for r in panel["records"]}) == 16


def test_variance_covariance_witness_is_algebraic_not_a_lucky_ci():
    rows = run_example(n_bootstrap=99)["rows"]
    low, high = rows
    for row in rows:
        assert (row["n_rows"], row["n_log_rows"], row["n_groups"]) == (16, 32, 8)
        assert row["mean_delta"] == 0
        assert row["sample_variance_left"] == pytest.approx(5.6)
        assert row["sample_variance_right"] == pytest.approx(5.6)
        assert row["sample_variance_delta"] == pytest.approx(row["variance_from_covariance"])
        assert row["bootstrap_cost"]["n_eligible_pairs"] == 16
        assert row["bootstrap_cost"]["delta"] == 0
    assert low["sample_covariance"] == pytest.approx(76 / 15)
    assert high["sample_covariance"] == pytest.approx(-5.6)
    assert low["sample_variance_delta"] == pytest.approx(16 / 15)
    assert high["sample_variance_delta"] == pytest.approx(22.4)
    assert low["exact_cluster_bootstrap_mean_variance"] == .125
    assert high["exact_cluster_bootstrap_mean_variance"] == 2.625
    assert high["sample_variance_delta"] / low["sample_variance_delta"] == pytest.approx(21)


def test_seed_and_identity_order_invariance():
    panel = fixed_fixture()["reverse_pairs"]
    expected = analyze_panel(**panel, n_bootstrap=99)
    shuffled = pd.DataFrame(panel["records"]).sample(frac=1, random_state=29).to_dict("records")
    assert analyze_panel(shuffled, panel["group_manifest"][::-1], n_bootstrap=99) == expected
    assert analyze_panel(**panel, n_bootstrap=99) == expected
    json.dumps(expected, allow_nan=False)


def test_fixed_seed_intervals_are_supplementary_evidence():
    payload = run_example()
    low, high = payload["rows"]
    assert low["ci95_low"] <= 0 <= low["ci95_high"]
    assert high["ci95_low"] <= 0 <= high["ci95_high"]
    assert high["ci95_high"] - high["ci95_low"] > low["ci95_high"] - low["ci95_low"]
    assert "not_AP517" in payload["definitions"]
    json.dumps(payload, allow_nan=False)


def test_fixture_is_fresh_and_missing_or_duplicate_identity_is_rejected():
    panel = fixed_fixture()["neighbor_pairs"]
    panel["records"][0]["cost_usd"] = 999
    assert fixed_fixture()["neighbor_pairs"]["records"][0]["cost_usd"] == 1
    panel = fixed_fixture()["neighbor_pairs"]
    with pytest.raises(ValueError):
        analyze_panel(panel["records"][:-1], panel["group_manifest"], n_bootstrap=9)
    with pytest.raises(ValueError):
        analyze_panel(panel["records"] + panel["records"][:1], panel["group_manifest"], n_bootstrap=9)
