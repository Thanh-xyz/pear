"""R1 development replay: full scope, cost units and unknowns stay explicit."""
from pathlib import Path

import pandas as pd
import pytest

from scripts.audit_rule_router import main
from src.labeling import LATENCY_SCOPE, TIERS
from src.rule_routing import build_rule_development, rule_replay_tables


@pytest.fixture
def rows():
    data = []
    questions = ["Tính 1 + 1", "Tính x^2", "Chứng minh x > 0", "a " * 41]
    for index, question in enumerate(questions):
        row = dict(id=str(index), source="synthetic", split="train", question=question)
        for tier, cost, latency in zip(TIERS, [0., .1, .5], [1., 3., 7.]):
            row.update({f"correct_{tier}": not (index == 1 and tier == "flash"),
                        f"cost_usd_{tier}": cost, f"latency_s_{tier}": latency,
                        f"latency_scope_{tier}": LATENCY_SCOPE})
        data.append(row)
    return pd.DataFrame(data).astype(object)


def test_hand_calculated_selected_policy_and_cost_is_total(rows):
    tables = rule_replay_tables(rows)
    r1 = tables["summary"].iloc[0]
    assert tables["routes"].tier.tolist() == ["local", "flash", "pro", "flash"]
    assert r1.scope_rows == 4 and r1.accuracy == .75
    assert r1.cost_total_usd == pytest.approx(.7)  # Per-question mean is .175.
    assert r1.model_latency_mean_s == 3.5
    assert pd.isna(r1.billed_cost_usd) and pd.isna(r1.router_overhead_mean_s)
    assert [r1[f"tier{i}_calls"] for i in range(3)] == [1, 2, 1]
    assert tables["by_source"].iloc[0].cost_total_usd == pytest.approx(.7)
    assert tables["by_rule"].scope_rows.sum() == 4


def test_baselines_compare_exact_same_scope_and_frozen_policy(rows):
    tables = rule_replay_tables(rows)
    summary = tables["summary"]
    assert len(summary) == 4 and summary.scope_rows.eq(4).all()
    assert summary.ordered_scope_ids_sha256.nunique() == 1
    assert summary.cost_total_usd.tolist() == pytest.approx([.7, 0., .4, 2.])
    assert summary.model_latency_mean_s.tolist() == [3.5, 1., 3., 7.]
    assert summary.policy.tolist() == ["R1_fixed_rules_v1", "B0_local", "B1_flash", "B2_pro"]


def test_selected_missing_preserves_denominator_and_nullable_full_metric(rows):
    rows.loc[0, "correct_local"] = None
    rows.loc[1, "cost_usd_flash"] = None
    result = rule_replay_tables(rows)
    r1 = result["summary"].iloc[0]
    assert r1.scope_rows == 4 and r1.correct_missing == 1 and pd.isna(r1.accuracy)
    assert r1.cost_missing == 1 and pd.isna(r1.cost_total_usd)
    assert r1.known_cost_subtotal_usd == pytest.approx(.6)
    assert len(result["routes"]) == 4


def test_unobserved_rule_is_kept_without_fake_accuracy(rows):
    result = rule_replay_tables(rows.iloc[:1])
    empty = result["by_rule"].query("scope_rows == 0")
    assert len(empty) == 3 and empty.accuracy.isna().all()
    assert empty.cost_total_usd.isna().all()


@pytest.mark.parametrize("split", ["val", "test", "", None])
def test_heldout_or_undeclared_scope_rejected(rows, split):
    rows.loc[0, "split"] = split
    with pytest.raises(ValueError, match="train-only"):
        rule_replay_tables(rows)


def test_unmeasured_determinism_and_inputs_remain_unchanged(rows):
    before = rows.copy(deep=True)
    first = rule_replay_tables(rows)
    second = rule_replay_tables(rows)
    for name in first:
        pd.testing.assert_frame_equal(first[name], second[name])
    pd.testing.assert_frame_equal(rows, before)


def test_measurement_is_per_route_only_and_baseline_time_stays_unknown(rows, monkeypatch):
    ticks = iter([0., .1, 1., 1.2, 2., 2.3, 3., 3.4])
    monkeypatch.setattr("eval.simulate.perf_counter", lambda: next(ticks))
    tables = rule_replay_tables(rows, measure_overhead=True)
    assert tables["routes"].router_overhead_s.tolist() == pytest.approx([.1, .2, .3, .4])
    assert tables["summary"].iloc[0].router_overhead_mean_s == pytest.approx(.25)
    assert tables["summary"].iloc[1:].router_overhead_mean_s.isna().all()
    with pytest.raises(StopIteration):
        next(ticks)


def test_input_audit_hash_mismatch_rejected_before_loading_dataset(tmp_path):
    path = tmp_path / "audit.json"
    path.write_text("{}")
    with pytest.raises(ValueError, match="hash drift"):
        build_rule_development(path, "0" * 64)


def test_cli_refuses_existing_evidence_without_running_audit(tmp_path):
    with pytest.raises(ValueError, match="overwrite"):
        main(["--audit", str(tmp_path / "absent.json"), "--audit-sha256", "0" * 64,
              "--output-dir", str(tmp_path)])
