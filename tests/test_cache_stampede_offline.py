"""AP317 integration: actual cache/pipeline/store, synthetic generation only."""
from threading import BrokenBarrierError, enumerate as threads

import pytest

from examples import cache_stampede_offline as demo


@pytest.mark.parametrize("count", [2, 3])
def test_accounting_and_repeated_invocations(tmp_path, count):
    first = demo.run_replay(root=tmp_path, request_count=count)
    second = demo.run_replay(root=tmp_path, request_count=count)
    assert first == second
    assert list(tmp_path.iterdir()) == []
    assert first["measurement_kind"] == "synthetic_concurrency"
    assert first["provider_price_usd"] is None
    assert first["production_latency_ms"] is None
    sequential = first["runs"]["sequential"]
    concurrent = first["runs"]["concurrent"]
    for run in (sequential, concurrent):
        assert run["initial"] == {"cache_entries": 0, "store_requests": 0}
        assert run["final_cache_entries"] == 1
        assert run["persisted_requests"] == run["stats"]["total_requests"] == count + 1
        assert run["responses"][-1] == {"request_id": count, "cached": True, "cost_usd": 0.0}
        assert run["calls_before_followup"] == run["generate_calls"]
        assert run["stats"]["unknown_cost_requests"] == 0
        assert run["persisted_cost_usd"] == pytest.approx(run["total_cost_usd"])
    assert sequential["generate_log"] == [{"request_id": 0, "cost_usd": 0.01}]
    assert [r["cached"] for r in sequential["responses"]] == [False] + [True] * count
    assert [r["cost_usd"] for r in sequential["responses"]] == [0.01] + [0.0] * count
    assert sequential["stats"]["cache_hits"] == count
    assert sequential["stats"]["cache_hit_rate"] == count / (count + 1)
    assert concurrent["before_release"] == dict(cache_entries=0, misses=count,
                                               generate_calls=count, store_requests=0)
    assert concurrent["generate_calls"] == count
    assert concurrent["generate_log"] == [{"request_id": i, "cost_usd": (i + 1) / 100}
                                          for i in range(count)]
    assert [r["cached"] for r in concurrent["responses"]] == [False] * count + [True]
    assert [r["cost_usd"] for r in concurrent["responses"]] == [(i + 1) / 100 for i in range(count)] + [0.0]
    assert concurrent["stats"]["total_cost_usd"] == pytest.approx(count * (count + 1) / 200)
    assert concurrent["stats"]["cache_hits"] == 1
    assert concurrent["stats"]["cache_hit_rate"] == 1 / (count + 1)
    assert not any(t.name.startswith("AP317") for t in threads())


def test_failed_participant_releases_peers_and_cleans_up(tmp_path, monkeypatch):
    original = demo._Clients.generate

    def fail_one(self, prompt):
        if self.barrier is not None and self.context.request_id == 0:
            raise RuntimeError("injected offline failure")
        return original(self, prompt)

    with monkeypatch.context() as patcher:
        patcher.setattr(demo._Clients, "generate", fail_one)
        with pytest.raises(BrokenBarrierError):
            demo.run_replay(root=tmp_path, timeout=0.2)
    assert not any(t.name.startswith("AP317") for t in threads())
    assert list(tmp_path.iterdir()) == []
    assert demo.run_replay(root=tmp_path)["runs"]["concurrent"]["generate_calls"] == 2


@pytest.mark.parametrize("kwargs", [{"request_count": 1}, {"request_count": True},
                                    {"timeout": 0}, {"timeout": float("nan")}])
def test_invalid_controls(kwargs):
    with pytest.raises(ValueError):
        demo.run_replay(**kwargs)
