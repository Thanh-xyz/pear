import json
import socket

import pandas as pd
import pytest

from examples import cache_cost_weighted_hits_offline as replay


def test_same_hit_rate_different_savings_and_reconciliation(monkeypatch):
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: pytest.fail("network forbidden"))
    result = replay.run_replay()
    a, b = result["summary"]
    assert a["requests"] == b["requests"] == 8
    assert a["hits"] == b["hits"] == 2
    assert a["hit_rate"] == b["hit_rate"] == 0.25
    assert a["baseline_usd"] == b["baseline_usd"] == pytest.approx(0.04)
    assert a["savings_usd"] == pytest.approx(0.0012)
    assert b["savings_usd"] == pytest.approx(0.0172)
    assert a["cost_weighted_hit_rate"] == pytest.approx(0.05)
    assert b["cost_weighted_hit_rate"] == pytest.approx(0.45)
    frame = pd.DataFrame(result["ledger"])
    groups = [part for _, part in frame.groupby("scenario", sort=False)]
    assert sorted(groups[0].counterfactual_solve_usd) == sorted(groups[1].counterfactual_solve_usd)
    assert groups[0].counterfactual_solve_usd.tolist() == groups[1].counterfactual_solve_usd.tolist()
    for summary, part in zip(result["summary"], groups):
        assert summary["initial_cache_size"] == 0
        assert summary["misses"] == summary["final_cache_size"] == 6
        assert set(part.loc[part.hit, "lookup_kind"]) == {"semantic"}
        assert part.loc[part.hit, "actual_solve_usd"].eq(0).all()
        assert part.loc[~part.hit, "actual_solve_usd"].tolist() == part.loc[~part.hit, "counterfactual_solve_usd"].tolist()
        assert summary["actual_usd"] == pytest.approx(part.actual_total_usd.sum())
        assert summary["savings_usd"] == pytest.approx(part.avoided_solve_usd.sum() - part.overhead_usd.sum())
        assert summary["savings_usd"] != pytest.approx(summary["naive_hit_rate_estimate_usd"])
        assert part.actual_total_ms.eq(part.counterfactual_solve_ms.where(~part.hit, 0) + part.overhead_ms).all()
    assert set(frame.review_status) == {"not_reviewed"}
    json.dumps(result, allow_nan=False)


def test_real_cache_instances_are_isolated(monkeypatch):
    objects = []
    original = replay.SemanticCache

    def factory(**kwargs):
        cache = original(**kwargs)
        objects.append(cache)
        return cache

    monkeypatch.setattr(replay, "SemanticCache", factory)
    first = replay.run_replay()
    assert len(objects) == 2 and objects[0] is not objects[1]
    assert first == replay.run_replay()
    assert first["fixture_sha256"] == replay.digest(replay.make_schedules())


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf"), True, None])
@pytest.mark.parametrize("field", ["overhead_usd", "overhead_ms"])
def test_bad_overhead_rejected(field, value):
    with pytest.raises(ValueError, match=field):
        replay.run_replay(**{field: value})


def test_overhead_and_seed_sensitivity_and_cli(tmp_path):
    zero = replay.run_replay(overhead_usd=0)
    high = replay.run_replay(overhead_usd=0.01)
    assert all(row["savings_usd"] < 0 for row in high["summary"])
    for a, b in zip(zero["summary"], high["summary"]):
        assert a["savings_usd"] - b["savings_usd"] == pytest.approx(0.08)
        assert a["hit_rate"] == b["hit_rate"]
    assert replay.run_replay(seed=17)["summary"] == replay.run_replay()["summary"]
    for rows in replay.make_schedules().values():
        assert len({row["question"] for row in rows}) == len(rows)
    path = tmp_path / "replay.json"
    replay.main(["--output", str(path)])
    assert json.loads(path.read_text()) == replay.run_replay()
