"""Synthetic accounting only: no sockets, models, server or persistent database."""
import json
from pathlib import Path
import runpy
import socket
import sqlite3

import pytest

from examples import proxy_stats_offline as example


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("External network forbidden")

    for name in ("connect", "connect_ex", "bind", "listen"):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, denied)
    original = sqlite3.connect

    def memory_only(database, *args, **kwargs):
        assert database == ":memory:"
        return original(database, *args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", memory_only)


def test_import_is_inert(monkeypatch, capsys):
    import proxy.app

    def denied(*args, **kwargs):
        raise AssertionError("Import constructed runtime dependency")

    monkeypatch.setattr(sqlite3, "connect", denied)
    monkeypatch.setattr(proxy.app, "create_app", denied)
    namespace = runpy.run_path(str(Path(example.__file__)))
    assert callable(namespace["run_example"])
    assert "app" not in namespace
    assert capsys.readouterr().out == ""


def test_reconcile_all_fixtures_and_denominators(monkeypatch):
    import proxy.pipeline

    def denied(*args, **kwargs):
        raise AssertionError("Stats must not construct an inference pipeline")

    monkeypatch.setattr(proxy.pipeline, "ProxyPipeline", denied)
    results = example.run_example()
    assert set(results) == {"complete", "missing", "no_baseline", "zero_baseline", "empty"}
    for case, result in results.items():
        example.reconcile(result["actual"], example.expected_stats(case))
    complete = results["complete"]["actual"]
    assert complete["total_requests"] == 6  # Includes cache hits and error row.
    assert complete["tier_counts"] == {"local": 2, "flash": 2, "pro": 2}
    assert complete["cache_hit_rate"] == pytest.approx(2 / 6)
    assert complete["estimated_savings_pct"] == pytest.approx(100 * (0.30 - 0.10) / 0.30)
    missing = results["missing"]["actual"]
    assert missing["known_cost_usd"] == pytest.approx(0.06)
    assert missing["unknown_cost_requests"] == 1
    assert missing["total_cost_usd"] is None
    assert missing["estimated_savings_vs_always_pro_usd"] is None
    assert missing["estimated_savings_pct"] is None
    assert missing["latency_ms_p50"] == 20
    assert missing["latency_ms_p95"] == 38
    assert results["empty"]["actual"]["known_cost_usd"] is None
    assert results["no_baseline"]["actual"]["estimated_savings_pct"] is None
    assert results["zero_baseline"]["actual"]["estimated_savings_pct"] is None


def test_cli_strict_json_and_nulls(capsys):
    example.main()
    text = capsys.readouterr().out

    def reject(value):
        raise AssertionError(f"Nonstandard JSON number: {value}")

    result = json.loads(text, parse_constant=reject)
    assert result["missing"]["actual"]["total_cost_usd"] is None
    assert 'null' in text
    assert json.loads(json.dumps(result, allow_nan=False)) == result


@pytest.mark.parametrize("change", [{"cache_hit_rate": 0.5},
                                  {"total_cost_usd": 0.06},
                                  {"estimated_savings_pct": 80.0},
                                  {"latency_ms_p95": 40.0}])
def test_reconciliation_rejects_partial_sum_and_wrong_denominators(change):
    expected = example.expected_stats("missing")
    with pytest.raises(AssertionError):
        example.reconcile({**expected, **change}, expected)
