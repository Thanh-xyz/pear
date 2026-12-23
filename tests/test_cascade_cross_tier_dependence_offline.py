"""Independent finite-count oracle, with all network/client access forbidden."""
from collections import Counter
from copy import deepcopy
import hashlib
import socket
import sys
import types

import pytest

from examples import cascade_cross_tier_dependence_offline as demo


@pytest.fixture(autouse=True)
def deny_live(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("offline test attempted network/default client")
    monkeypatch.setattr(socket, "socket", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    client = types.ModuleType("src.llm_client")
    client.get_client = denied
    monkeypatch.setitem(sys.modules, "src.llm_client", client)


def test_locked_tapes_and_marginals():
    f = demo.fixed_fixture()
    before = deepcopy(f)
    payload = demo.run_example(f)
    assert f == before
    assert payload["fixture_sha256"] == hashlib.sha256(demo.canonical(before).encode()).hexdigest()
    assert len({i["id"] for i in f["items"]}) == 8
    assert all(isinstance(i["id"], str) for i in f["items"])
    a, b = payload["potential_marginals"].values()
    assert a == b
    for tier, consensus, correct, positions in (
        ("local", 4, 2, [6, 2, 2]), ("flash", 6, 4, [4, 4, 4]),
        ("pro", 8, 8, [8, 8, 0]),
    ):
        assert a[tier]["consensus"]["count"] == consensus
        assert a[tier]["consensus_correct"] == demo.fraction(correct, 8)
        assert [v["count"] for v in a[tier]["vote_correct_by_position"]] == positions
    # Only Flash tape addresses change, as a whole-tape multiset permutation.
    for perm in f["flash_permutations"].values():
        assert Counter(tuple(f["flash_pool"][i]) for i in perm) == Counter(map(tuple, f["flash_pool"]))


def test_independent_counting_table_and_actual_dispatch(monkeypatch):
    original = demo.cascade.run_self_consistency_cascade
    invocations = []

    def spy(*args, **kwargs):
        invocations.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(demo.cascade, "run_self_consistency_cascade", spy)
    payload = demo.run_example()
    assert invocations == [dict(k=3, min_votes=2, temperature=.7)] * 16
    # Hand-counted oracle: local accepts q00..03 (two correct), rest go Flash.
    reference = {
        "complementary": dict(answers=["42", "42", "99", "99", "42", "42", "42", "42"],
                              finals=["local"] * 4 + ["flash"] * 4,
                              flash_correct=4, final_correct=6, calls=36, seconds=48., usd=.144),
        "overlapping": dict(answers=["42", "42", "99", "99", "99", "99", "42", "42"],
                            finals=["local"] * 4 + ["flash"] * 2 + ["pro"] * 2,
                            flash_correct=0, final_correct=4, calls=42, seconds=72., usd=.744),
    }
    for summary in payload["summaries"]:
        regime = summary["regime"]
        expected = reference[regime]
        rows = [r for r in payload["rows"] if r["regime"] == regime]
        assert [r["result"]["answer"] for r in rows] == expected["answers"]
        assert [r["result"]["final_tier"] for r in rows] == expected["finals"]
        assert summary["flash_correct_all_potential"] == demo.fraction(4, 8)
        assert summary["flash_correct_given_escalated"] == demo.fraction(expected["flash_correct"], 4)
        assert summary["final_correct"] == demo.fraction(expected["final_correct"], 8)
        assert summary["escalated_ids"] == ["q04", "q05", "q06", "q07"]
        assert summary["calls_count"] == expected["calls"]
        assert summary["latency_s"] == expected["seconds"]
        assert summary["cost_usd"] == pytest.approx(expected["usd"])
        for i, row in enumerate(rows):
            tiers = ["local"] * 3 + (["flash"] * 3 if i >= 4 else [])
            if expected["finals"][i] == "pro":
                tiers += ["pro"] * 3
            assert [c["tier"] for c in row["ledger"]] == tiers
            assert len(row["ledger"]) == row["result"]["calls_count"]
            for call, trace in zip(row["ledger"], row["result"]["trace"]):
                assert call["id"] == row["id"]
                assert {k: call[k] for k in trace} == trace
                assert call["vote"] in (0, 1, 2)
    # No Pro observations means unknown conditional accuracy, not measured zero.
    assert payload["summaries"][0]["pro_correct_given_escalated"] == demo.fraction(0, 0)


def test_hash_binds_potential_undispatched_tapes():
    fixture = demo.fixed_fixture()
    baseline = demo.run_example(fixture)
    fixture["items"][0]["pro"][0] = "77"
    changed = demo.run_example(fixture)
    assert changed["fixture_sha256"] != baseline["fixture_sha256"]
    assert changed["rows"] == baseline["rows"]
