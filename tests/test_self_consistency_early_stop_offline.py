"""Offline prefix certificates and full-k production equivalence."""
from itertools import product
import socket
import sys
import types

import pytest

from examples import self_consistency_early_stop_offline as ex


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network/default client forbidden")
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    client = types.ModuleType("src.llm_client")
    client.__getattr__ = forbidden
    monkeypatch.setitem(sys.modules, "src.llm_client", client)


def compare(local, flash=None, pro=None, min_votes=2):
    k = len(local)
    return ex.compare_tape(ex.synthetic_tape({
        "local": local, "flash": flash or ["22"] * k, "pro": pro or ["22"] * k}),
        k=k, min_votes=min_votes)


def test_exhaustive_and_real_baseline(monkeypatch):
    real = ex.run_self_consistency_cascade
    calls = []

    def observed(*args, **kwargs):
        calls.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(ex, "run_self_consistency_cascade", observed)
    result = ex.run_example()
    table = result["table"]
    assert len(table) == len(calls) == 810
    assert table.equivalent.all()
    assert (table.saved_calls >= 0).all() and (table.saved_calls > 0).any()
    for (k, tier), group in table.groupby(["k", "varied_tier"]):
        assert set(group.votes) == set(product(("11", "22", ""), repeat=k))
    assert ex.run_example()["input_sha256"] == result["input_sha256"]


@pytest.mark.parametrize("k,m", [(4, 2), (3, 1), (0, 1), (3, 4),
                                     (True, 1), (3, True), (3.0, 2)])
def test_reject_outside_domain_before_dispatch(k, m):
    def forbidden(**kwargs):
        pytest.fail("must reject before dispatch")
    with pytest.raises(ValueError):
        ex.run_prefix(forbidden, "unused", k=k, min_votes=m)


def test_multitier_impossibility_and_prefix_telemetry():
    result = compare(["", "", "11"], ["11", "22", ""], ["22", "22", "11"])
    assert result["equivalent"]
    prefix = result["prefix"]
    assert [d["decision"] for d in prefix["decisions"]] == ["escalate", "escalate", "accept"]
    assert [d["observed"] for d in prefix["decisions"]] == [2, 3, 2]
    assert prefix["calls_count"] == 7 and result["saved"]["calls"] == 2
    assert prefix["latency_s"] == 24
    assert prefix["cost_usd"] == pytest.approx(.024)
    for d in prefix["decisions"]:
        if d["decision"] == "escalate":
            assert d["leader_count"] + d["remaining"] < 2
        else:
            assert d["leader_count"] >= 2


def test_wrong_consensus_is_not_gold_and_normalizer_is_current():
    result = compare([" 99 ", "99", "11"])
    assert result["equivalent"] and result["prefix"]["answer"] == "99"
    assert result["prefix"]["final_tier"] == "local"
    assert result["saved"]["calls"] == 1  # hypothetical correct answer 11 is irrelevant


def test_terminal_fallback_cannot_peek_at_uncalled_last_vote():
    result = compare(["", "", ""], ["", "", ""], ["", "", "11"])
    assert result["equivalent"] and result["prefix"]["answer"] == "11"
    assert result["prefix"]["acceptance"] == "fallback"
    assert sum(s["tier"] == "pro" for s in result["prefix"]["trace"]) == 3


def test_missing_called_metadata_and_missing_skipped_metadata():
    tape = ex.synthetic_tape({t: ["11"] * 3 for t in ex.TIERS})
    tape["local"][0] = ("11", {})
    result = ex.compare_tape(tape)
    assert result["equivalent"]
    assert result["prefix"]["cost_usd"] is None
    assert result["prefix"]["latency_s"] is None
    assert result["prefix"]["known_latency_s"] == 2
    assert result["prefix"]["unknown_latency_count"] == 1
    assert result["saved"]["latency_s"] is None
    tape["local"][0] = ("11", {"cost_usd": .001, "latency_s": 1})
    tape["local"][2] = ("11", {})
    result = ex.compare_tape(tape)
    assert result["prefix"]["latency_s"] == 3
    assert result["prefix"]["cost_usd"] == pytest.approx(.003)
    assert result["baseline"]["latency_s"] is None


def test_no_savings_and_higher_threshold():
    result = compare(["11", "22", "11"])
    assert result["equivalent"] and result["saved"]["calls"] == 0
    assert result["saved"]["latency_s"] == 0
    for votes in product(("11", "22", ""), repeat=3):
        assert compare(list(votes), min_votes=3)["equivalent"]


def test_trace_is_exact_dispatched_prefix():
    tape = ex.synthetic_tape({t: ["11", "11", "22"] for t in ex.TIERS})
    result = ex.compare_tape(tape)
    assert [s["response"] for s in result["prefix"]["trace"]] == ["11", "11"]
    assert result["prefix"]["calls_count"] == 2
    with pytest.raises(ValueError):
        ex.compare_tape({"local": []})
