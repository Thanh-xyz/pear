from copy import deepcopy
import json

import pytest

from examples import cache_val_lock_offline as example


def test_selection_and_metric_denominators():
    val, holdout = example.build_fixture()
    lock, sweep = example.select_on_val(val)
    assert len(sweep) == 6
    assert lock["selected"] == {"theta": .95, "require_same_numbers": True}
    replay = example.replay_locked(lock, holdout)
    assert len(replay["metrics"]) == 1
    assert any(r["wrong_entry_hits"] for r in sweep)
    row = replay["metrics"][0]
    assert row["wrong_entry_hits"] == 1
    assert row["correct_hit_precision"] == pytest.approx(2 / 3)
    for r in sweep + replay["metrics"]:
        assert r["evaluated_hits"] == r["tp"] + r["false_hits"] + r["wrong_entry_hits"]
        assert r["correct_hit_precision_denominator"] == r["evaluated_hits"]
        assert r["total_queries"] == r["evaluated_hits"] + r["misses"]
        for outcome, count in (("hit", r["evaluated_hits"]), ("miss", r["misses"])):
            for percentile in (50, 95):
                latency = r[f"{outcome}_latency_ms_p{percentile}"]
                assert (latency is None) if count == 0 else (latency >= 0)


def test_holdout_labels_and_answers_cannot_change_selection():
    val, holdout = example.build_fixture()
    lock, _ = example.select_on_val(val)
    before = deepcopy(lock)
    original = example.replay_locked(lock, holdout)
    for row in holdout:
        row["pair"]["is_paraphrase"] = not row["pair"]["is_paraphrase"]
        row["pair"]["base_answer"] = "changed synthetic outcome"
    changed = example.replay_locked(lock, holdout)
    assert original["metrics"][0]["correct_entry_hits"] != changed["metrics"][0]["correct_entry_hits"]
    assert original["selected"] == changed["selected"] == before["selected"]
    assert lock == before == example.select_on_val(val)[0]


@pytest.mark.parametrize("field", ["group_id", "id"])
def test_reject_overlap(field):
    val, holdout = example.build_fixture()
    lock, _ = example.select_on_val(val)
    holdout[0][field] = val[0][field]
    with pytest.raises(ValueError, match="overlap"):
        example.replay_locked(lock, holdout)


def test_no_feasible_configuration_is_explicit_and_skips_evaluation(monkeypatch):
    val, holdout = example.build_fixture()
    val[0]["pair"]["is_paraphrase"] = False
    val[0]["pair"]["query_embedding"] = val[0]["pair"]["base_embedding"]
    lock, _ = example.select_on_val(val)
    assert lock["selected"] is None
    assert lock["status"] == "no_feasible_configuration"
    def forbidden(*args, **kwargs):
        pytest.fail("no holdout fallback permitted")
    monkeypatch.setattr(example, "evaluate_cache_thresholds", forbidden)
    assert example.replay_locked(lock, holdout)["metrics"] == []


def test_lock_persisted_before_single_config_replay(tmp_path, monkeypatch):
    real = example.evaluate_cache_thresholds
    calls = []
    def observed(pairs, **kwargs):
        calls.append(kwargs)
        if len(calls) == 2:
            lock = json.loads((tmp_path / "lock.json").read_text())
            assert kwargs == {"thresholds": (lock["selected"]["theta"],),
                              "require_same_numbers_options": (lock["selected"]["require_same_numbers"],)}
        return real(pairs, **kwargs)
    monkeypatch.setattr(example, "evaluate_cache_thresholds", observed)
    example.run_example(tmp_path)
    assert len(calls) == 2
    with pytest.raises(FileExistsError):
        example.run_example(tmp_path)


def test_tampering_rejected():
    val, holdout = example.build_fixture()
    lock, _ = example.select_on_val(val)
    lock["selected"]["theta"] = .90
    with pytest.raises(ValueError, match="integrity"):
        example.replay_locked(lock, holdout)


def test_fixture_manifest_and_order_stability():
    val, holdout = example.build_fixture()
    lock, _ = example.select_on_val(val)
    assert lock == example.select_on_val(list(reversed(val)))[0]
    replay = example.replay_locked(lock, holdout)
    assert len(lock["validation_manifest"]) == len(replay["holdout_manifest"]) == 6
    assert len({r["group_id"] for r in val}) == 3
    for row in val:
        item = next(r for r in lock["validation_manifest"] if r["id"] == row["id"])
        assert item["content_sha256"] == example.digest(row["pair"])
