"""Declared graph shapes versus actual tokenizer tensors, fake CPU only."""
import sys

import numpy as np
import pytest

from test_phobert_tokenizer_boundary import boundary, router_for
from test_phobert_onnx_input_validation import replace_tokenizer_output


NAMES = ["token_type_ids", "attention_mask", "input_ids"]


def declare(monkeypatch, shapes):
    session = sys.modules["onnxruntime"].InferenceSession
    original = session.get_inputs

    def metadata(self):
        inputs = original(self)
        for inp in inputs:
            if inp.name in shapes:
                inp.shape = shapes[inp.name]
        return inputs

    monkeypatch.setattr(session, "get_inputs", metadata)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("shape", [[], [2], [1, 2, 3]])
def test_declared_rank_rejected_before_tokenizing(boundary, monkeypatch, name, shape):
    boundary.input_names = NAMES
    declare(monkeypatch, {name: shape})
    router = router_for(boundary, "onnx")
    with pytest.raises(RuntimeError, match=f"{name}.*rank 2"):
        router.predict_proba(["1 2", "3 4"])
    assert not router.is_loaded
    assert boundary.token_calls == []
    assert boundary.feeds == []


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("shape,axis", [([1, None], 0), ([None, 3], 1), ([None, 0], 1)])
def test_static_mismatch_never_runs_and_valid_retry_recovers(
    boundary, monkeypatch, name, shape, axis,
):
    boundary.input_names = NAMES
    declare(monkeypatch, {name: shape})
    router = router_for(boundary, "onnx")
    with pytest.raises(ValueError, match=f"{name}.*static dimension {axis}"):
        router.predict_proba(["1 2", "3 4"])
    assert boundary.feeds == []
    if shape[1] == 0:
        return  # Empty token tensors are independently forbidden.
    rows = ["1 2"] if axis == 0 else ["1 2 3", "4 5 6"]
    assert router.predict_proba(rows).shape == (len(rows), 3)
    assert len(boundary.feeds) == 1


@pytest.mark.parametrize("name", NAMES)
def test_static_batch_rejects_short_final_batch(boundary, monkeypatch, name):
    boundary.input_names = NAMES
    declare(monkeypatch, {name: [2, 2]})
    with pytest.raises(ValueError, match=f"{name}.*static dimension 0"):
        router_for(boundary, "onnx").predict_proba(["1 2", "3 4", "5 6"])
    assert len(boundary.feeds) == 1  # Only the full batch reached run.
    assert boundary.feeds[0][name].shape == (2, 2)


@pytest.mark.parametrize("shape", [None, [None, None], ["batch", "tokens"],
                                   ("batch", 2), [None, np.int64(2)],
                                   ["same_symbol", "same_symbol"]])
def test_dynamic_and_undeclared_shapes_preserve_short_batch(boundary, monkeypatch, shape):
    boundary.input_names = NAMES
    boundary.input_types = dict(zip(NAMES, ["tensor(int32)", "tensor(int64)", "tensor(int32)"]))
    declare(monkeypatch, dict.fromkeys(NAMES, shape))
    result = router_for(boundary, "onnx").predict_proba(["1 2", "3 4", "5 6"])
    assert result.shape == (3, 3)
    assert [feed["input_ids"].shape for feed in boundary.feeds] == [(2, 2), (1, 2)]
    np.testing.assert_array_equal(boundary.feeds[-1]["input_ids"], [[5, 6]])


@pytest.mark.parametrize("name", NAMES)
def test_actual_tokenizer_width_not_requested_max_length(boundary, monkeypatch, name):
    boundary.input_names = NAMES
    declare(monkeypatch, {name: [None, 2]})

    def wider(feed):
        return {key: np.ones((2, 3), dtype=value.dtype) for key, value in feed.items()}

    replace_tokenizer_output(monkeypatch, wider)
    with pytest.raises(ValueError, match=f"{name}.*static dimension 1"):
        router_for(boundary, "onnx", max_length=8).predict_proba(["1 2", "3 4"])
    assert boundary.feeds == []


@pytest.mark.parametrize("shape", ["batch,tokens", 2, [True, 2], [None, -1],
                                   [None, 2.0], [None, object()], [np.bool_(True), 2]])
def test_unsupported_metadata_fails_closed(boundary, monkeypatch, shape):
    declare(monkeypatch, {"input_ids": shape})
    with pytest.raises(RuntimeError, match="input_ids.*unsupported shape"):
        router_for(boundary, "onnx").predict_proba(["1 2"])
    assert boundary.feeds == []
    assert boundary.token_calls == []
