"""Independent arithmetic oracles; no real model imports or network allowed."""
import builtins
import hashlib
import json
import math
import socket

import pytest

from examples.phobert_cold_start_offline import run_example, run_scenario, write_artifact


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network forbidden")

    for name in ("connect", "connect_ex"):
        monkeypatch.setattr(socket.socket, name, forbidden)
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)
    original = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name.split(".")[0] in {"torch", "transformers", "onnxruntime", "huggingface_hub", "pyvi"}:
            raise AssertionError("Model library import forbidden: " + name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)


def percentile(values, q):
    # Independent of numpy and of the example's benchmark implementation.
    ordered = sorted(values)
    rank = (len(ordered) - 1) * q
    low, high = math.floor(rank), math.ceil(rank)
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def assert_summary(summary, expected):
    assert summary["n"] == len(expected)
    assert summary["mean_ms"] == pytest.approx(sum(expected) / len(expected))
    assert summary["p50_ms"] == pytest.approx(percentile(expected, .5))
    assert summary["p95_ms"] == pytest.approx(percentile(expected, .95))


@pytest.mark.parametrize("warmup", [0, 2])
def test_cold_warm_and_reused_instances(tmp_path, warmup):
    result = run_scenario(tmp_path, warmup)
    primary, fresh = result["primary"], result["fresh_instance"]
    assert primary["loader_calls"] == fresh["loader_calls"] == 1
    assert primary["first_request"]["latency_ms"] == 120 + 17
    assert fresh["first_request"]["latency_ms"] == 120 + 17
    assert not primary["first_request"]["loaded_before"]
    assert not fresh["first_request"]["loaded_before"]
    assert all(r["loaded_before"] for r in primary["requests"][1:])
    expected_warmup = [11, 9][:warmup]
    assert [r["latency_ms"] for r in primary["excluded_warmup"]] == expected_warmup
    assert [r["latency_ms"] for r in primary["steady_requests"]] == [8, 12, 6, 10, 14]
    assert primary["logits_calls_ms"] == [17] + expected_warmup + [8, 12, 6, 10, 14, 7, 9, 11]
    assert_summary(primary["steady_benchmark"], [8, 12, 6, 10, 14])
    assert_summary(primary["reuse_benchmark"], [7, 9, 11])
    assert primary["steady_benchmark"]["p50_ms"] == pytest.approx(10)
    assert primary["steady_benchmark"]["p95_ms"] == pytest.approx(13.6)
    # Every scheduled ms is reconciled; neither load nor warmup leaks into steady statistics.
    elapsed = 2 * (120 + 17) + sum(expected_warmup) + 50 + 27
    assert result["synthetic_elapsed_ms"] == elapsed
    assert len(result["loader_events"]) == 2
    assert [e["end_ms"] - e["start_ms"] for e in result["loader_events"]] == [120, 120]
    for instance in (primary, fresh):
        for request in instance["requests"]:
            assert request["end_ms"] - request["start_ms"] == request["latency_ms"]
            assert request["probabilities"][0] == pytest.approx([.5, .7310585786, .2689414214])
    payload = json.dumps(result["schedule"], sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert result["schedule_sha256"] == hashlib.sha256(payload.encode()).hexdigest()


def test_json_artifact_is_reproducible_and_explicitly_synthetic(tmp_path):
    fixture_dir = tmp_path / "empty"
    fixture_dir.mkdir()
    output = tmp_path / "artifacts" / "cold_start.json"
    result = write_artifact(output, fixture_dir)
    assert json.loads(output.read_text(encoding="utf-8")) == result
    assert result == run_example(fixture_dir)
    assert result["synthetic_only"] is True
    assert result["model_inference_measured"] is False
    assert result["checkpoint_cpu_latency_ms"] is None
    assert result["monetary_cost"] is None
    assert len(result["limitations"]) >= 5
    assert list(fixture_dir.iterdir()) == []


@pytest.mark.parametrize("warmup", [-1, 1, True, 2.0, "2"])
def test_fixed_schedule_rejects_unsupported_warmup(tmp_path, warmup):
    with pytest.raises(ValueError, match="warmup"):
        run_scenario(tmp_path, warmup)


def test_checkpoint_directory_is_not_accepted(tmp_path):
    (tmp_path / "config.json").write_text("{}")
    with pytest.raises(ValueError, match="empty"):
        run_example(tmp_path)
