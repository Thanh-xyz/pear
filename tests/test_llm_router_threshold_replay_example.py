"""No-network parity checks for single-batch synthetic threshold replay."""
from dataclasses import replace
import json
import socket

import pandas as pd
import pytest

from examples.llm_router_threshold_replay_offline import (
    FIXTURE, THRESHOLDS, FakeFactory, collect_batch, fixture_hash,
    replay_batch, run_example, threshold_column,
)
from src.routers import llm_router


@pytest.fixture(autouse=True)
def forbid_live(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/DNS/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket, "gethostbyname", forbidden)
    monkeypatch.setattr(llm_router, "_default_client_factory", forbidden)


def test_example_order_fallback_and_single_batch_accounting():
    result = run_example()
    table = result["table"]
    assert table.id.tolist() == [r.id for r in FIXTURE]
    assert table.difficulty.tolist() == [1, 2, 3, 4, 5, None, None]
    assert table.fallback.tolist() == [False] * 5 + [True, True]
    assert table.tier_fixed.tolist() == [0, 0, 1, 2, 2, 2, 2]
    assert result["generation_calls"] == 7
    assert result["replay_generation_calls"] == 0
    summary = result["router_telemetry_original_batch"]
    assert summary["n_calls"] == 7  # Not 7 * number of thresholds.
    assert summary["n_parse_errors"] == summary["n_client_errors"] == 1
    assert summary["total_router_cost_usd"] is None
    assert summary["mean_router_latency_s"] is None
    assert summary["unknown_cost_calls"] == 7
    for threshold in THRESHOLDS:
        assert table[threshold_column(threshold)].tolist()[-2:] == [2, 2]
    assert table[threshold_column(0)].tolist() == [0] * 5 + [2, 2]
    assert table[threshold_column(1)].tolist() == [0, 1, 2, 2, 2, 2, 2]


@pytest.mark.parametrize("threshold", THRESHOLDS + (0.25001, 0.75001))
def test_full_parity_with_real_router_using_fake_client(threshold):
    batch = collect_batch()
    table = replay_batch(batch, [threshold])
    # Independent oracle calls exist only inside this test, not replay/production.
    factory = FakeFactory(FIXTURE)
    router = llm_router.LLMRouter(client_factory=factory, examples=())
    tiers, observations = router.route_with_telemetry([r.question for r in FIXTURE], threshold)
    assert table[threshold_column(threshold)].tolist() == tiers
    assert observations == json.loads(batch.observations_json)
    assert factory.calls == 7


def test_replay_cannot_generate_and_does_not_mutate_batch(monkeypatch):
    batch = collect_batch()
    before = repr(batch)
    def forbidden(*args, **kwargs):
        raise AssertionError("Replay attempted generation or re-rating")
    monkeypatch.setattr(FakeFactory, "__call__", forbidden)
    monkeypatch.setattr(llm_router.LLMRouter, "route_with_telemetry", forbidden)
    first = replay_batch(batch)
    pd.testing.assert_frame_equal(first, replay_batch(batch))
    assert repr(batch) == before
    assert all(row["cost_usd"] is row["latency_s"] is None
               for row in json.loads(batch.observations_json))


def test_empty_batch_and_permutation():
    empty = collect_batch([])
    assert replay_batch(empty).empty
    assert empty.generation_calls == 0
    assert json.loads(empty.telemetry_json)["n_calls"] == 0
    assert empty.original_tiers == ()
    order = (6, 2, 0, 5, 4, 1, 3)
    shuffled = tuple(FIXTURE[i] for i in order)
    result = replay_batch(collect_batch(shuffled))
    assert result.id.tolist() == [r.id for r in shuffled]
    expected = replay_batch(collect_batch()).set_index("id").sort_index()
    pd.testing.assert_frame_equal(result.set_index("id").sort_index(), expected)
    assert fixture_hash(shuffled) != fixture_hash()
    assert fixture_hash(tuple(FIXTURE)) == fixture_hash()


@pytest.mark.parametrize("threshold", [-0.1, 1.01, float("nan"), float("inf"), True, None, "0.5"])
def test_invalid_thresholds(threshold):
    with pytest.raises(ValueError):
        replay_batch(collect_batch([]), [threshold])


@pytest.mark.parametrize("thresholds", [[], [0.5, 0.5], [0, 0.0]])
def test_empty_or_duplicate_thresholds(thresholds):
    with pytest.raises(ValueError):
        replay_batch(collect_batch([]), thresholds)


@pytest.mark.parametrize("bad_id", ["", " ", None, 1, FIXTURE[0].id])
def test_invalid_or_duplicate_ids_fail_before_generation(bad_id, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Invalid IDs dispatched a client")
    monkeypatch.setattr(FakeFactory, "__call__", forbidden)
    with pytest.raises(ValueError, match="IDs"):
        collect_batch([FIXTURE[0], replace(FIXTURE[1], id=bad_id)])
