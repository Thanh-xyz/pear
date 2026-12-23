"""Independent hand-calculated accounting oracles; no real timing thresholds."""
import builtins
import importlib
import json
import math
import socket
import sys

import numpy as np
import pytest


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/checkpoint access forbidden")

    for name in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, name, forbidden)
    for name in ("create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)
    original = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name.split(".")[0] in {"torch", "transformers", "onnxruntime", "huggingface_hub", "pyvi"}:
            raise AssertionError("Heavy backend import forbidden: " + name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)
    from src.routers.phobert import PhoBERTRouter

    monkeypatch.setattr(PhoBERTRouter, "_load_local_checkpoint", forbidden)
    monkeypatch.setattr(PhoBERTRouter, "benchmark_latency_ms", forbidden)


@pytest.fixture
def harness():
    # Execute module import under the offline guard, not during test collection.
    name = "examples.phobert_batch_accounting_offline"
    sys.modules.pop(name, None)
    return importlib.import_module(name)


@pytest.mark.parametrize("size,sizes,durations,elapsed,rate,average", [
    (1, [1, 1, 1, 1, 1], [8, 8, 8, 8, 8], 40, 125, 8),
    (2, [2, 2, 1], [10, 10, 8], 28, 5000 / 28, 5.6),
    (4, [4, 1], [14, 8], 22, 5000 / 22, 4.4),
])
def test_dispatch_order_and_hand_calculated_accounting(harness, size, sizes, durations, elapsed, rate, average):
    result = harness.run_scenario(size)
    assert result["n_questions"] == 5
    assert result["dispatch_count"] == math.ceil(5 / size)
    events = result["dispatches"]
    assert [event["size"] for event in events] == sizes
    assert [event["elapsed_ms"] for event in events] == durations
    assert [q for event in events for q in event["questions"]] == list(harness.QUESTIONS)
    end = 0
    for event, duration in zip(events, durations):
        assert event["start_ms"] == end
        end += duration
        assert event["end_ms"] == end
    assert end == result["batch_elapsed_ms"] == elapsed
    assert result["throughput_questions_per_s"] == pytest.approx(rate)
    assert result["amortized_ms_per_question"] == pytest.approx(average)
    assert result["request_latency_quantiles"] is None
    assert result["request_latency_observations"] is None
    # Hard-coded logits oracle independent of the example's mapping and sigmoid.
    logits = [(-2, 0, 2), (-1, 1, .5), (0, -2, 1), (1, 2, -1), (2, -1, -2)]
    expected = [[1 / (1 + math.exp(-x)) for x in row] for row in logits]
    np.testing.assert_allclose(result["probabilities"], expected, rtol=1e-14)


def test_reproducible_json_and_batch_invariant_probabilities(harness):
    result = harness.run_example()
    assert result == harness.run_example()
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    assert result["synthetic_only"] is True
    assert result["model_inference_measured"] is False
    assert result["checkpoint_cpu_latency_ms"] is None
    assert result["monetary_cost"] is None
    scenarios = result["scenarios"]
    assert [s["batch_size"] for s in scenarios] == [1, 2, 4]
    for scenario in scenarios:
        assert scenario["synthetic_only"] is True
        assert scenario["probabilities"] == scenarios[0]["probabilities"]
        assert scenario["request_latency_quantiles"] is None


@pytest.mark.parametrize("invalid", [0, -1, 3, 5, True, 2.0, "2", None])
def test_fixed_schedule_rejects_other_batch_sizes(harness, invalid):
    with pytest.raises(ValueError, match="batch_size"):
        harness.run_scenario(invalid)


def test_offline_guards_are_active(harness):
    with pytest.raises(AssertionError, match="forbidden"):
        socket.create_connection(("example.invalid", 443))
    with pytest.raises(AssertionError, match="forbidden"):
        __import__("torch")
