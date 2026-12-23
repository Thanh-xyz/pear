"""Offline harness tests: no assertion about host-dependent execution speed."""
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from examples.phobert_backend_comparison_offline import (
    BACKENDS, QUESTIONS, compare_backends, fixture_logits,
)
from src.routers.phobert import PhoBERTRouter


def test_equal_outputs_and_explicit_measurement_conditions():
    result = compare_backends(fixture_logits(), warmup=3, batch_size=2)
    table = result["table"]
    assert table.backend.tolist() == list(BACKENDS)
    assert table.parity_pass.all()
    assert table.max_abs_probability_error.tolist() == [0., 0., 0.]
    assert table.route_changes.tolist() == [0, 0, 0]
    assert table.n.tolist() == [len(QUESTIONS)] * 3
    for field, expected in {
        "measurement_kind": "injected_logits", "device": "cpu", "word_segment": False,
        "max_length": 256, "batch_size": 2, "timed_batch_size": 1, "warmup": 3,
        "latency_unit": "ms/question", "threshold": .5,
    }.items():
        assert table[field].tolist() == [expected] * 3
    assert {"p50_ms", "p95_ms", "mean_ms"} <= set(table.columns)
    assert not result["model_inference_measured"]
    assert result["checkpoint_cpu_latency_ms"] is None
    assert result["outputs"]["pytorch"]["routes"] == [0, 1, 2]


@pytest.mark.parametrize(("logits", "route_changes"), [
    ([3., -1., 0.], 0), ([-2., 2., 0.], 1),
])
def test_detects_probability_drift_even_without_route_change(logits, route_changes):
    fns = fixture_logits()
    original = fns["onnx"]

    def changed(batch):
        values = original(batch).copy()
        for i, question in enumerate(batch):
            if question == QUESTIONS[0]:
                values[i] = logits
        return values

    fns["onnx"] = changed
    row = compare_backends(fns)["table"].set_index("backend").loc["onnx"]
    assert row.max_abs_probability_error > row.probability_atol
    assert row.route_changes == route_changes
    assert not row.parity_pass
    assert row.threshold == .5


def test_warmup_excluded_from_n_and_percentiles(monkeypatch):
    # Predict/route collect four batches before each benchmark (3 questions / 2).
    # Every benchmark then has four warmup calls and three timed calls.
    phase_calls = {backend: [] for backend in BACKENDS}
    fns = {}
    for backend, callback in fixture_logits().items():
        def record(batch, backend=backend, callback=callback):
            phase_calls[backend].append(list(batch))
            return callback(batch)
        fns[backend] = record
    clock = iter([0., .001, 1., 1.003, 2., 2.005] * 3)
    monkeypatch.setattr("src.routers.phobert.perf_counter", lambda: next(clock))
    result = compare_backends(fns, warmup=4)
    for calls in phase_calls.values():
        assert len(calls) == 11
        assert calls[4:8] == [[QUESTIONS[0]]] * 4
        assert calls[8:] == [[q] for q in QUESTIONS]
    assert result["table"].n.tolist() == [3, 3, 3]
    np.testing.assert_allclose(result["table"].p50_ms, 3.)
    np.testing.assert_allclose(result["table"].p95_ms, 4.8)
    with pytest.raises(StopIteration):
        next(clock)


def test_segmentation_is_explicit_and_backend_loaders_never_called(monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("checkpoint loading forbidden")
    monkeypatch.setattr(PhoBERTRouter, "_load_local_checkpoint", reject)
    result = compare_backends(fixture_logits(), word_segment=True,
                              segmenter=lambda s: s.replace("Học sinh", "Học_sinh"))
    assert result["table"].parity_pass.all()
    with pytest.raises(ValueError, match="segmenter"):
        compare_backends(fixture_logits(), word_segment=True)


@pytest.mark.parametrize("kwargs", [
    {"questions": []}, {"questions": "not a list"}, {"threshold": 1.1},
    {"warmup": -1}, {"warmup": True}, {"probability_atol": float("nan")},
    {"probability_atol": -1}, {"max_length": 7}, {"batch_size": 0},
])
def test_invalid_conditions(kwargs):
    with pytest.raises(ValueError):
        compare_backends(fixture_logits(), **kwargs)


def test_missing_backend_rejected():
    with pytest.raises(ValueError, match="three backends"):
        compare_backends({"pytorch": fixture_logits()["pytorch"]})


def test_fresh_process_without_backend_imports_or_network():
    script = '''
import sys
class RejectImports:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'pyvi', 'onnxruntime'}:
            raise AssertionError(fullname)
def reject_network(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo'}:
        raise AssertionError(event)
sys.meta_path.insert(0, RejectImports())
sys.addaudithook(reject_network)
from examples.phobert_backend_comparison_offline import compare_backends, fixture_logits
assert compare_backends(fixture_logits())["table"].parity_pass.all()
'''
    subprocess.run([sys.executable, "-B", "-c", script], check=True,
                   cwd=Path(__file__).resolve().parents[1])
