import json
import socket

import pytest

from examples.cache_overhead_break_even_offline import (
    ASSUMED_MS, break_even, offline_only, run_example,
)


@pytest.fixture
def result(monkeypatch):
    def denied(*args, **kwargs):
        pytest.fail("Network forbidden independently by test")
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    return run_example()


def test_correctness_and_actual_event_accounting(result):
    for pair in result["paired"]:
        off, on = pair["off"], pair["on"]
        assert [r["answer"] for r in off["records"]] == [r["answer"] for r in on["records"]]
        assert all(r["answer"] == r["gold"] for r in on["records"])
        n = pair["requests"]
        assert off["counts"] == {"encoder": 0, "lookup": 0, "generation": n, "router": n, "put": 0}
        assert on["counts"] == {"encoder": 6, "lookup": n, "generation": 3, "router": 3, "put": 3}
        assert on["matches"] == {"exact": n - 4, "semantic": 1, "miss": 3, "disabled": 0}
        assert [r["counts"].get("encoder", 0) for r in on["records"][:5]] == [1, 2, 2, 0, 1]
        for run in (off, on):
            assert run["assumed_serial_ms"] == sum(e["assumed_exclusive_ms"] for e in run["event_ledger"])
            assert run["real_cost_usd"] is None
            assert run["real_token_usage"] is None
            assert run["measured_end_to_end_ms"] is None
        assert pair["real_cost_savings_usd"] is None


def test_witness_and_reversal(result):
    low, high = result["paired"]
    assert low["generations_avoided"] == 2
    assert (low["off"]["assumed_serial_ms"], low["on"]["assumed_serial_ms"]) == (525, 851)
    assert low["assumed_time_saved_ms"] == -326
    assert high["generations_avoided"] == 17
    assert (high["off"]["assumed_serial_ms"], high["on"]["assumed_serial_ms"]) == (2100, 1001)
    assert high["assumed_time_saved_ms"] == 1099
    for pair in (low, high):
        assert pair["formula_time_saved_ms"] == pair["assumed_time_saved_ms"]
        assert (pair["hit_rate"] > pair["break_even_hit_rate"]) == (pair["assumed_time_saved_ms"] > 0)


def test_formula_at_boundary_and_under_other_assumptions():
    for q in (0., .5, 1.):
        n = 20
        threshold = break_even(n, q, ASSUMED_MS)
        h, m = n * threshold, n * (1 - threshold)
        e, l, g, r, p = (ASSUMED_MS[k] for k in ("encoder", "lookup", "generation", "router", "put"))
        assert h * (g + r) - n * l - (2 * m + q * h - 1) * e - m * p == pytest.approx(0)
    fast = run_example({**ASSUMED_MS, "encoder": 0., "lookup": 0., "put": 0.})
    assert all(p["assumed_time_saved_ms"] > 0 for p in fast["paired"])


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), True])
def test_invalid_duration(bad):
    with pytest.raises(ValueError):
        run_example({**ASSUMED_MS, "encoder": bad})


def test_network_guard():
    with offline_only(), pytest.raises(AssertionError, match="forbids network"):
        socket.create_connection(("example.invalid", 443))


def test_deterministic_json(result):
    assert json.dumps(result, sort_keys=True, allow_nan=False) == json.dumps(run_example(), sort_keys=True, allow_nan=False)
