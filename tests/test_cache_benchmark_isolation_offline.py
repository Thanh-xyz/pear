from copy import deepcopy
import json
import socket

import pytest

from examples import cache_benchmark_isolation_offline as replay


def test_isolation_and_accounting(monkeypatch):
    objects = []
    original = replay.ProxyPipeline

    def tracked(**kwargs):
        pipeline = original(**kwargs)
        objects.append((pipeline, kwargs["cache"], kwargs["store"], kwargs["client_factory"]))
        return pipeline

    monkeypatch.setattr(replay, "ProxyPipeline", tracked)
    fixtures = deepcopy(replay.FIXTURES)
    before = deepcopy(fixtures)
    result = replay.run_replay(fixtures)
    assert fixtures == before
    assert result["fixture_sha256"] == replay.digest(before)
    assert result["order_invariant"]
    assert len(objects) == len(result["runs"]) == 8
    for column in range(4):
        assert len({id(items[column]) for items in objects}) == 8
    for run in result["runs"]:
        enabled = run["cache_enabled"]
        warm = run["schedule"] == "warm-start"
        expected_hits = (3 if warm else 2) if enabled else 0
        ev = run["evaluation"]
        assert ev == {"requests": 5, "hits": expected_hits, "misses": 5 - expected_hits,
                      "generate_calls": 5 - expected_hits,
                      "fake_cost_usd": (5 - expected_hits) * 0.01}
        assert run["initial_cache_size"] == run["initial_store_requests"] == 0
        assert run["evaluation_start_cache_size"] == int(enabled and warm)
        assert run["final_cache_size"] == (3 if enabled else 0)
        assert run["warmup"]["requests"] == int(warm)
        assert run["warmup"]["generate_calls"] == int(warm)
        assert run["actual_generate_calls"] == ev["generate_calls"] + int(warm)
        assert len(run["generate_log"]) == run["actual_generate_calls"]
        assert run["persisted_requests"] == 5 + int(warm)
        assert [r["fixture_id"] for r in run["records"] if r["phase"] == "evaluation"] == list(replay.SCHEDULES[run["schedule"]]["request_ids"])
        for row in run["records"]:
            assert row["generate_calls"] == int(not row["cached"])
            if row["cached"]:
                assert row["fake_cost_usd"] == 0
                assert row["route_reason"] == "cache_hit:exact"
    # Compare independently in the test, not just the harness's assertion flag.
    for config in replay.CONFIGS:
        for schedule in replay.SCHEDULES:
            pair = [r for r in result["runs"] if r["config"] == config and r["schedule"] == schedule]
            assert pair[0]["evaluation"] == pair[1]["evaluation"]
    json.dumps(result, allow_nan=False)


def test_unknown_cost_is_not_zero():
    result = replay.run_replay(fake_cost_usd=None)
    assert result["provider_price_usd"] is None
    for run in result["runs"]:
        assert run["evaluation"]["fake_cost_usd"] is None
        for row in run["records"]:
            assert row["fake_cost_usd"] == (0 if row["cached"] else None)
    json.dumps(result, allow_nan=False)


def test_network_and_default_clients_denied():
    from src.chains import chain
    import src.llm_client

    with replay.network_blocked():
        for call in (lambda: socket.create_connection(("example.invalid", 443)),
                     lambda: chain._default_client_factory("flash"),
                     lambda: src.llm_client.get_client("flash")):
            with pytest.raises(AssertionError, match="forbids"):
                call()


def test_cli_strict_json(tmp_path):
    path = tmp_path / "manifest.json"
    replay.main(["--output", str(path)])
    result = json.loads(path.read_text(), parse_constant=lambda value: pytest.fail(value))
    assert result["task_id"] == "AP140"
    assert len(result["runs"]) == 8
