"""Lock per-request percentile pooling; only tmp_path SQLite, never live APIs."""
import json
from pathlib import Path
import socket
import sqlite3

import pytest

from examples.proxy_pooled_percentiles_offline import (
    compare_batches, linear_percentile, run_example, synthetic_batches,
)


@pytest.fixture(autouse=True)
def offline_only(monkeypatch, tmp_path):
    real_connect = sqlite3.connect
    connections = []

    def connect(database, *args, **kwargs):
        assert Path(database).resolve().is_relative_to(tmp_path.resolve())
        connection = real_connect(database, *args, **kwargs)
        connections.append(connection)
        return connection

    def denied(*args, **kwargs):
        raise AssertionError("network forbidden in AP330")

    monkeypatch.setattr(sqlite3, "connect", connect)
    for name in ("socket", "create_connection", "getaddrinfo", "gethostbyname",
                 "gethostbyname_ex", "gethostbyaddr"):
        monkeypatch.setattr(socket, name, denied)
    yield
    for connection in connections:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")


@pytest.mark.parametrize("missing", [False, True])
def test_pooled_percentiles_are_not_batch_averages(tmp_path, missing):
    batches = synthetic_batches(missing=missing)
    result = compare_batches(tmp_path, batches)
    assert [b["request_count"] for b in result["batches"]] == (
        [5, 11] if missing else [3, 10]
    )
    assert [b["latency_observed_count"] for b in result["batches"]] == [3, 10]
    pooled = result["pooled"]
    assert pooled["request_count"] == pooled["stats"]["total_requests"] == (16 if missing else 13)
    assert pooled["latency_observed_count"] == 13
    for p, expected, batch_values in ((50, 30.0, [20.0, 30.0]),
                                      (95, 1400.0, [902.0, 1127.0])):
        key = f"latency_ms_p{p}"
        assert [b["stats"][key] for b in result["batches"]] == pytest.approx(batch_values)
        comparison = result["comparisons"][key]
        assert comparison["pooled"] == pytest.approx(expected)
        assert comparison["oracle"] == pytest.approx(expected)
        assert comparison["batch_mean"] == pytest.approx(sum(batch_values) / 2)
        weighted = sum(v * len(b) for v, b in zip(batch_values, batches)) / sum(map(len, batches))
        assert comparison["request_weighted_batch_mean"] == pytest.approx(weighted)
        assert comparison["batch_mean"] != pytest.approx(expected)
        assert weighted != pytest.approx(expected)
    # Missing telemetry must not silently introduce three artificial zero-ms rows.
    if missing:
        zero_filled = [v if v is not None else 0.0 for batch in batches for v in batch]
        assert linear_percentile(zero_filled, 95) == pytest.approx(1250.0)
        assert pooled["stats"]["latency_ms_p95"] != pytest.approx(1250.0)


@pytest.mark.parametrize("batches", [[[None] * 2, [None] * 5], [[], []]])
def test_no_observed_latency_is_null_not_zero(tmp_path, batches):
    result = compare_batches(tmp_path, batches)
    assert result["pooled"]["request_count"] == sum(map(len, batches))
    assert result["pooled"]["latency_observed_count"] == 0
    for comparison in result["comparisons"].values():
        assert all(value is None for value in comparison.values())
    assert json.loads(json.dumps(result, allow_nan=False))["pooled"]["stats"]["latency_ms_p95"] is None


def test_real_zero_latency_remains_an_observation(tmp_path):
    result = compare_batches(tmp_path, [[0.0, None], [10.0]])
    assert result["pooled"]["request_count"] == 3
    assert result["pooled"]["latency_observed_count"] == 2
    assert result["comparisons"]["latency_ms_p50"]["pooled"] == pytest.approx(5.0)
    assert result["comparisons"]["latency_ms_p95"]["pooled"] == pytest.approx(9.5)


def test_repartition_and_order_do_not_change_pooled_percentiles(tmp_path):
    batches = synthetic_batches(missing=True)
    rows = [v for batch in batches for v in batch]
    first = compare_batches(tmp_path / "original", batches)
    second = compare_batches(tmp_path / "repartitioned", [rows[::-1][:8], rows[::-1][8:]])
    for key in ("latency_ms_p50", "latency_ms_p95"):
        assert first["pooled"]["stats"][key] == second["pooled"]["stats"][key]
        assert second["comparisons"][key]["pooled"] == pytest.approx(second["comparisons"][key]["oracle"])


def test_example_runs_all_cases_and_serializes_strict_json(tmp_path):
    results = json.loads(json.dumps(run_example(tmp_path), allow_nan=False))
    assert set(results) == {"complete", "missing", "all_missing"}
    for case in ("complete", "missing"):
        assert results[case]["comparisons"]["latency_ms_p95"]["pooled"] == pytest.approx(1400)


def test_linear_oracle_known_interpolation():
    assert linear_percentile([], 95) is None
    assert linear_percentile([7], 95) == 7
    assert linear_percentile([100, 0], 95) == 95
    assert linear_percentile([100, 0], 0) == 0
    assert linear_percentile([100, 0], 100) == 100
    with pytest.raises(ValueError):
        linear_percentile([1], 101)
