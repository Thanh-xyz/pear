"""Fail-closed ONNX metadata names, using only the guarded fake CPU boundary."""
from itertools import permutations
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from test_phobert_tokenizer_boundary import boundary, router_for


def assert_preflight_failure_then_retry(boundary, monkeypatch, metadata, reason):
    session = sys.modules["onnxruntime"].InferenceSession
    original = session.get_inputs
    monkeypatch.setattr(session, "get_inputs", lambda self: metadata)
    router = router_for(boundary, "onnx")
    with pytest.raises(RuntimeError, match=reason) as caught:
        router.predict_proba(["1 2"])
    assert "model.onnx" in str(caught.value)
    assert not router.is_loaded
    assert router.checkpoint_metadata == {}
    assert boundary.token_calls == []
    assert boundary.feeds == []

    # The same router must rebuild after preflight failure, not cache a bad closure.
    monkeypatch.setattr(session, "get_inputs", original)
    actual = router.predict_proba(["1 2"])
    assert router.is_loaded
    assert len(boundary.token_calls) == len(boundary.feeds) == 1
    np.testing.assert_allclose(actual, 1 / (1 + np.exp(-np.array([[.1, .2, .03]]))))


@pytest.mark.parametrize("second_type", ["tensor(int64)", "tensor(int32)"])
def test_duplicate_names_never_collapse_and_retry_succeeds(boundary, monkeypatch, second_type):
    metadata = [SimpleNamespace(name="input_ids", type="tensor(int64)"),
                SimpleNamespace(name="input_ids", type=second_type)]
    assert_preflight_failure_then_retry(
        boundary, monkeypatch, metadata, "index 1.*duplicate name 'input_ids'",
    )


@pytest.mark.parametrize("bad", [
    SimpleNamespace(type="tensor(int64)"),
    *[SimpleNamespace(name=name, type="tensor(int64)")
      for name in [None, "", " ", "\t\n", 17, False, [], {}, b"input_ids"]],
], ids=["absent", "none", "empty", "space", "whitespace", "integer", "bool",
        "list", "dict", "bytes"])
@pytest.mark.parametrize("index", [0, 1])
def test_invalid_names_fail_before_dispatch_and_allow_retry(boundary, monkeypatch, bad, index):
    metadata = [SimpleNamespace(name="input_ids", type="tensor(int64)")]
    metadata.insert(index, bad)
    assert_preflight_failure_then_retry(
        boundary, monkeypatch, metadata, f"index {index}.*missing or invalid name",
    )


@pytest.mark.parametrize("names", list(permutations(
    ["input_ids", "attention_mask", "token_type_ids"],
)))
def test_permuted_valid_names_preserve_feed_and_mixed_dtypes(boundary, names):
    boundary.input_names = list(names)
    boundary.input_types = {"input_ids": "tensor(int32)",
                            "attention_mask": "tensor(int64)",
                            "token_type_ids": "tensor(int32)"}
    router = router_for(boundary, "onnx")
    actual = router.predict_proba(["1 2", "3"])
    assert router.is_loaded
    feed, = boundary.feeds
    assert list(feed) == list(names)
    for name, expected, dtype in [
        ("input_ids", [[1, 2], [3, 0]], np.int32),
        ("attention_mask", [[1, 1], [1, 0]], np.int64),
        ("token_type_ids", [[0, 0], [0, 0]], np.int32),
    ]:
        assert feed[name].dtype == np.dtype(dtype)
        np.testing.assert_array_equal(feed[name], expected)
    np.testing.assert_allclose(
        actual, 1 / (1 + np.exp(-np.array([[.1, .2, .03], [.3, .1, .03]]))),
    )
