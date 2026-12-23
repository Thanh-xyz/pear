import copy
import json

import pytest

from examples import price_val_lock_replay_offline as harness


def test_hand_calculation_and_strict_json():
    report = harness.run_example()
    json.dumps(report, allow_nan=False)
    selections = report["lock"]["selections"]
    assert [r["optimal_tau"] for r in selections] == [0.5, 0.7]
    assert [r["total_cost_usd"] for r in selections] == [6.0, 4.0]
    assert [r["achieved_accuracy"] for r in selections] == [1.0, 1.0]
    replay = report["replay"]["results"]
    # tau .5: local,local,flash,flash => T,F,F,T; 0+0+3+3.
    # tau .7: local,local,pro,pro => T,F,T,F; 0+0+2+2.
    assert [r["accuracy"] for r in replay] == [0.5, 0.5]
    assert [r["total_cost_usd"] for r in replay] == [6.0, 4.0]
    assert [[x["tier"] for x in r["routes"]] for r in replay] == [
        ["local", "local", "flash", "flash"], ["local", "local", "pro", "pro"]]


def test_holdout_correctness_cannot_select_and_no_holdout_sweep(monkeypatch):
    val, holdout = harness.build_fixture()
    original = harness.run_price_sensitivity_ablation
    calls = []

    def guarded(frame, *args, **kwargs):
        assert set(frame.split) == {"val"}
        calls.append(frame.id.tolist())
        return original(frame, *args, **kwargs)

    monkeypatch.setattr(harness, "run_price_sensitivity_ablation", guarded)
    lock = harness.select_on_val(val)
    before = copy.deepcopy(lock)
    first = harness.replay_locked(lock, holdout)
    for tier in harness.TIERS:
        holdout[f"correct_{tier}"] = True
    second = harness.replay_locked(lock, holdout)
    assert lock == before == harness.select_on_val(val)
    assert len(calls) == 2
    assert [r["locked_tau"] for r in first["results"]] == [r["locked_tau"] for r in second["results"]]
    assert [r["accuracy"] for r in second["results"]] == [1.0, 1.0]


def test_permutation_preserves_identity_hashes_and_metrics():
    val, holdout = harness.build_fixture()
    lock = harness.select_on_val(val)
    assert lock == harness.select_on_val(val.iloc[[2, 0, 3, 1]])
    replay = harness.replay_locked(lock, holdout)
    assert replay == harness.replay_locked(lock, holdout.iloc[[3, 1, 0, 2]])
    for row in replay["results"]:
        assert [r["id"] for r in row["routes"]] == sorted(holdout.id)
        assert {r["id"]: r["group_id"] for r in row["routes"]} == dict(zip(holdout.id, holdout.group_id))


@pytest.mark.parametrize("case", ["infeasible", "unknown_local", "unknown_pro"])
def test_unselected_never_falls_back(case):
    val, holdout = harness.build_fixture()
    kwargs = {}
    if case == "infeasible":
        kwargs["thresholds"] = (0.0,)
    elif case == "unknown_local":
        val.loc[0, "cost_local"] = "unknown"
    else:
        val.loc[0, "cost_pro"] = None
    lock = harness.select_on_val(val, **kwargs)
    assert all(r["optimal_tau"] is None for r in lock["selections"])
    for row in harness.replay_locked(lock, holdout)["results"]:
        assert row["status"] == "unselected"
        assert row["locked_tau"] is row["total_cost_usd"] is row["accuracy"] is None
        assert row["routes"] == []


def test_unknown_holdout_cost_preserves_locked_tau():
    val, holdout = harness.build_fixture()
    lock = harness.select_on_val(val)
    holdout.loc[2, "cost_pro"] = "unknown"
    replay = harness.replay_locked(lock, holdout)["results"]
    assert replay[0]["status"] == "replayed"  # unexecuted Pro cost irrelevant
    assert replay[1]["status"] == "cost_unknown"
    assert replay[1]["locked_tau"] == 0.7
    assert replay[1]["total_cost_usd"] is None


@pytest.mark.parametrize("column", ["id", "group_id"])
def test_reject_split_overlap(column):
    val, holdout = harness.build_fixture()
    holdout.loc[0, column] = val.loc[0, column]
    with pytest.raises(ValueError, match="overlap"):
        harness.replay_locked(harness.select_on_val(val), holdout)


def test_reject_tampered_lock_and_duplicate_id():
    val, holdout = harness.build_fixture()
    lock = harness.select_on_val(val)
    lock["selections"][0]["optimal_tau"] = 1.0
    with pytest.raises(ValueError, match="hash mismatch"):
        harness.replay_locked(lock, holdout)
    val.loc[1, "id"] = val.loc[0, "id"]
    with pytest.raises(ValueError, match="duplicate id"):
        harness.select_on_val(val)
