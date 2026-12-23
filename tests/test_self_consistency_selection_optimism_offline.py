from copy import deepcopy

import pandas as pd
import pytest

from examples import self_consistency_selection_optimism_offline as demo


def test_fixture_deterministic_disjoint_and_not_reviewed():
    a, b = demo.fixture(), demo.fixture()
    assert demo.fixture_hash(a) == demo.fixture_hash(b)
    demo.validate_panels(a)
    for key in ("group_id", "question_id"):
        assert set(a.loc[a.panel == "selection", key]).isdisjoint(
            a.loc[a.panel == "confirmation", key])
    assert a.groupby("panel").size().to_dict() == {"confirmation": 240, "selection": 12}
    assert set(a.review_status) == {"not_reviewed"}
    assert all(isinstance(x, str) for x in a.gold)


def test_reproducible_positive_witness_not_universal_law():
    a, b = demo.run_example(), demo.run_example()
    pd.testing.assert_frame_equal(a["summary"], b["summary"])
    assert a["lock_sha256"] == b["lock_sha256"]
    assert a["seed"] == 522
    assert a["observed_gap"] > 0  # Only this frozen fixture is a witness.
    assert len(a["comparison"].policy_id.unique()) == 1
    assert a["summary"].loc[a["summary"].panel == "selection"].shape[0] == len(demo.CANDIDATES)
    assert set(a["summary"].loc[a["summary"].panel == "confirmation", "policy_id"]) == {
        demo.BASELINE.policy_id, a["lock"]["selected_policy_id"]}


@pytest.mark.parametrize("mutation", ["gold", "tape"])
def test_confirmation_cannot_change_selection_or_lock(mutation):
    original = demo.run_example()
    frame = deepcopy(demo.fixture())
    confirmation = frame.panel == "confirmation"
    if mutation == "gold":
        frame.loc[confirmation, "gold"] = "9999"
    else:
        for index in frame.index[confirmation]:
            frame.at[index, "tape"] = {tier: ["9999"] * 5 for tier in demo.TIERS}
    mutated = demo.run_example(frame)
    assert original["lock"] == mutated["lock"]
    assert original["lock_sha256"] == mutated["lock_sha256"]
    assert original["fixture_sha256"] != mutated["fixture_sha256"]
    assert mutated["comparison"].iloc[1].accuracy == 0
    pd.testing.assert_frame_equal(
        original["summary"].query("panel == 'selection'"),
        mutated["summary"].query("panel == 'selection'"))


def test_selector_rejects_confirmation_and_has_frozen_tie_break():
    rows = pd.DataFrame([{"panel": "selection", "policy_id": p.policy_id,
                          "accuracy": 0.5, "calls_total": 24} for p in demo.CANDIDATES])
    assert demo.select_policy(rows.sample(frac=1, random_state=7)) == demo.CANDIDATES[0]
    rows.loc[1, "calls_total"] = 12
    assert demo.select_policy(rows) == demo.CANDIDATES[1]
    rows.loc[2, "accuracy"] = 0.75
    assert demo.select_policy(rows) == demo.CANDIDATES[2]
    with pytest.raises(ValueError, match="selection-panel"):
        demo.select_policy(rows.assign(panel="confirmation"))
    with pytest.raises(ValueError, match="selection-panel"):
        demo.select_policy(pd.concat([rows, rows.assign(panel="confirmation")]))
    with pytest.raises(ValueError, match="predeclared"):
        demo.select_policy(rows.iloc[:1])


def test_summary_denominators_and_cumulative_calls_latency():
    output = demo.run_example()
    for row in output["summary"].itertuples():
        items = output["outcomes"].query("panel == @row.panel and policy_id == @row.policy_id")
        assert row.n_questions == row.n_groups == len(items)
        assert row.accuracy == row.n_correct / row.n_questions
        assert row.acceptance_coverage == row.n_consensus_accepted / row.n_questions
        assert row.calls_total == items.calls.sum()
        assert row.calls_per_question == row.calls_total / row.n_questions
        assert (items.calls % row.k == 0).all()
        assert items.calls.between(row.k, 3 * row.k).all()
        per_tier_latency = items.final_tier.map({"local": 1, "flash": 3, "pro": 7}) * row.k
        assert per_tier_latency.tolist() == items.serial_latency_s.tolist()


def test_fallback_is_not_acceptance_and_real_helper_is_invoked(monkeypatch):
    frame = demo.fixture().query("panel == 'selection'").iloc[:1].copy()
    frame.at[frame.index[0], "tape"] = {tier: ["10", "20", "30", "40", "42"]
                                          for tier in demo.TIERS}
    calls = []
    real = demo.run_self_consistency_cascade

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(demo, "run_self_consistency_cascade", spy)
    result = demo.replay_panel(frame, demo.Policy(5, 5)).iloc[0]
    assert len(calls) == 1
    assert result.correct and not result.accepted_by_consensus
    assert result.final_tier == "pro" and result.calls == 15
    assert result.serial_latency_s == 35


def test_rejects_shared_groups():
    frame = demo.fixture()
    frame.loc[frame.panel == "confirmation", "group_id"] = frame.iloc[0].group_id
    with pytest.raises(ValueError, match="independent group"):
        demo.validate_panels(frame)
