"""Independent hand arithmetic for the synthetic example, not held-out replay."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from examples.tier_price_ablation_offline import build_fixture, run_example


def test_fixture_is_synthetic_disjoint_and_reproducibly_hashed():
    train, val, scores = build_fixture()
    assert len(train) == 2 and len(val) == 4 and scores.shape == (4, 3)
    assert set(train.group_id).isdisjoint(val.group_id)
    for frame in (train, val):
        assert frame.id.is_unique
        assert all(isinstance(x, str) for x in [*frame.id, *frame.group_id])
        assert set(frame.source) == {"synthetic"}
    report = run_example()
    canonical = json.dumps(report["fixture"], sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert report["fixture_sha256"] == hashlib.sha256(canonical.encode()).hexdigest()
    assert report["seed"] == 42 and report["selection_split"] == "val"
    assert report == run_example()
    json.dumps(report, allow_nan=False)


def test_tiers_match_hand_routes_and_savings():
    tiers = run_example()["tier_count"]
    # LLLL, LLFF, LLPP, PPPP versus FFFF, FFFF, PPPP, PPPP.
    assert [r["accuracy"] for r in tiers["three_tier"]] == [.5, 1, 1, 1]
    assert [r["accuracy"] for r in tiers["two_tier"]] == [1, 1, 1, 1]
    assert [r["total_cost_usd"] for r in tiers["three_tier"]] == [0, 2*3, 2*4, 4*4]
    assert [r["total_cost_usd"] for r in tiers["two_tier"]] == [4*3, 4*3, 4*4, 4*4]
    assert [r["pct_local"] for r in tiers["three_tier"]] == [100, 50, 50, 0]
    assert [r["pct_local"] for r in tiers["two_tier"]] == [0]*4
    assert [r["local_cost_savings_usd"] for r in tiers["comparison"]] == [12, 6, 8, 0]
    assert [r["local_cost_savings_pct"] for r in tiers["comparison"]] == [100, 50, 50, 0]


def test_half_price_switches_cheapest_feasible_threshold():
    original, half = run_example()["price_sensitivity"]
    for row, tau, cost, baseline in [(original, .5, 6, 16), (half, .7, 4, 8)]:
        assert row["optimal_tau"] == tau
        assert row["achieved_accuracy"] == 1 >= .95 * 1
        assert row["total_cost_usd"] == cost
        assert row["b2_cost_usd"] == baseline
        assert row["cost_ratio_vs_b2"] == pytest.approx(cost / baseline)
    assert original["total_cost_usd"] == min(6, 8, 16)
    assert half["total_cost_usd"] == min(6, 4, 8)
    assert original["pct_flash"] == 50 and half["pct_pro"] == 50


@pytest.mark.parametrize("case", ["unknown_selected_local_cost", "unknown_pro_baseline_cost",
                                  "infeasible_grid_local_only"])
def test_no_false_optimum(case):
    for row in run_example()["edge_cases"][case]:
        for field in ("optimal_tau", "achieved_accuracy", "total_cost_usd", "cost_ratio_vs_b2"):
            assert row[field] is None
        if case == "unknown_pro_baseline_cost":
            assert row["b2_cost_usd"] is None


def test_zero_denominator_is_undefined_but_zero_cost_optimum_is_valid():
    edges = run_example()["edge_cases"]
    for row in edges["zero_cost_price"]:
        assert row["optimal_tau"] == .5 and row["achieved_accuracy"] == 1
        assert row["total_cost_usd"] == row["b2_cost_usd"] == 0
        assert row["cost_ratio_vs_b2"] is None
    for row in edges["zero_cost_comparison"]:
        assert row["local_cost_savings_usd"] == 0
        assert row["local_cost_savings_pct"] is None


def test_import_does_not_analyze_or_write_and_cli_is_json(tmp_path):
    root = str(Path(__file__).resolve().parents[1])
    env = dict(os.environ, PYTHONPATH=root, PYTHONDONTWRITEBYTECODE="1")
    code = """
import eval.ablation as a
def forbidden(*args, **kwargs):
    raise AssertionError('analysis executed on import')
a.run_tier_count_ablation = forbidden
a.run_price_sensitivity_ablation = forbidden
import examples.tier_price_ablation_offline
"""
    imported = subprocess.run([sys.executable, "-c", code], cwd=tmp_path,
                              env=env, capture_output=True, text=True, check=True)
    assert imported.stdout == ""
    assert list(tmp_path.iterdir()) == []
    cli = subprocess.run([sys.executable, "-m", "examples.tier_price_ablation_offline"],
                         cwd=tmp_path, env=env, capture_output=True, text=True, check=True)
    assert json.loads(cli.stdout) == run_example()
    assert list(tmp_path.iterdir()) == []
