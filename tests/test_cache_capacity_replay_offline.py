"""Independent list-based reference and integration invariants for AP333."""
from collections import Counter
from itertools import product
import socket

import pytest

from examples import cache_capacity_replay_offline as demo
from src.cache import SemanticCache


def reference(schedule, capacity, policy):
    resident, events, seen = [], [], []
    for key in schedule:
        hit, evicted = key in resident, None
        distance = None
        if key in seen:
            previous = len(seen) - 1 - seen[::-1].index(key)
            distance = len(set(seen[previous + 1:]))
        if hit:
            if policy == "LRU":
                resident.remove(key)
                resident.append(key)
        else:
            if len(resident) >= capacity:
                evicted = resident.pop(0)
            resident.append(key)
        events.append((hit, evicted, resident.copy(), distance))
        seen.append(key)
    return events


@pytest.mark.parametrize("capacity", [True, False, 0, -1, 1.0, "2", None])
def test_strict_capacity(capacity):
    with pytest.raises(ValueError, match="positive integer"):
        demo.CapacityCache(capacity, "FIFO")


def test_invalid_policy():
    with pytest.raises(ValueError, match="policy"):
        demo.CapacityCache(2, "random")


@pytest.mark.parametrize("policy", ["FIFO", "LRU"])
@pytest.mark.parametrize("capacity", [1, 2, 3])
def test_every_event_against_independent_reference(policy, capacity):
    schedules = [*demo.SCHEDULES.values(), (), *product("ABC", repeat=4)]
    for schedule in schedules:
        run = demo.replay(schedule, capacity, policy)
        observed = [(e["hit"], e["evicted"], e["residents"], e["reuse_distance"])
                    for e in run["events"]]
        assert observed == reference(schedule, capacity, policy)
        summary = run["summary"]
        assert summary["hits"] + summary["misses"] == len(schedule)
        assert summary["solver_calls"] == summary["misses"]
        assert summary["correct_answers_observed"] == len(schedule)
        assert summary["latency_total_modeled_ms"] == (
            summary["hits"] + 21.5 * summary["misses"])
        for e in run["events"]:
            assert e["source_question_id"] == (e["question_id"] if e["hit"] else None)
            assert e["match_type"] == ("exact" if e["hit"] else None)


def test_paired_reuse_distance_and_full_working_set():
    short, long = (demo.SCHEDULES[n] for n in ("short_reuse", "long_reuse"))
    assert Counter(short) == Counter(long) == Counter(A=3, B=3, C=3)
    for policy in ("FIFO", "LRU"):
        assert demo.replay(short, 2, policy)["summary"]["hits"] == 6
        assert demo.replay(long, 2, policy)["summary"]["hits"] == 0
        for schedule in (short, long):
            s = demo.replay(schedule, 3, policy)["summary"]
            assert s["misses"] == s["compulsory_misses"] == 3
            assert s["noncompulsory_misses"] == s["evictions"] == 0
    schedule = demo.SCHEDULES["policy_witness"]
    assert demo.replay(schedule, 2, "FIFO")["summary"]["hits"] == 1
    assert demo.replay(schedule, 2, "LRU")["summary"]["hits"] == 2


def test_real_cache_fresh_cells_and_reproducible_report():
    wrapper = demo.CapacityCache(2, "LRU")
    assert isinstance(wrapper.cache, SemanticCache)
    assert wrapper.cache.threshold == SemanticCache().threshold == 0.95
    assert wrapper.cache.require_same_numbers is True
    report = demo.run_example()
    assert report == demo.run_example()
    assert len(report["runs"]) == 18
    for run in report["runs"]:
        assert run["events"][0]["hit"] is False
        assert run["summary"]["latency_hit_modeled_ms"] in (None, 1.0)
    assert report["wall_clock_latency_ms"] is None
    assert report["provider_cost_usd"] is report["token_usage"] is None


def test_network_and_default_clients_are_blocked():
    with demo.offline_only():
        from src.llm_client import get_client
        from src.chains.chain import _default_client_factory
        for call in (lambda: socket.create_connection(("example.invalid", 443)),
                     lambda: socket.getaddrinfo("example.invalid", 443),
                     lambda: get_client("flash"),
                     lambda: _default_client_factory("flash")):
            with pytest.raises(AssertionError, match="AP333 forbids"):
                call()
