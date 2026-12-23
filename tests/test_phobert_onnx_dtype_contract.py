"""Metadata-driven ONNX feed contract; synthetic CPU session, network forbidden."""
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from test_phobert_tokenizer_boundary import boundary, router_for
from test_phobert_onnx_input_validation import BAD_INPUTS, replace_tokenizer_output


NAMES = ["token_type_ids", "attention_mask", "input_ids"]


@pytest.mark.parametrize("types", [
    ["tensor(int32)"] * 3,
    ["tensor(int64)"] * 3,
    ["tensor(int32)", "tensor(int64)", "tensor(int32)"],
    ["tensor(int64)", "tensor(int32)", "tensor(int64)"],
])
@pytest.mark.parametrize("source", [np.int32, np.int64, np.uint64])
def test_feed_dtype_and_values_follow_metadata_by_name(boundary, monkeypatch, types, source):
    boundary.input_names = NAMES
    boundary.input_types = dict(zip(NAMES, types))
    expected = []

    def transform(feed):
        result = {name: value.astype(source) for name, value in feed.items()}
        expected.append(result)
        return result

    replace_tokenizer_output(monkeypatch, transform)
    router_for(boundary, "onnx").predict_proba(["1 2", "3", "4 5"])
    assert [len(feed["input_ids"]) for feed in boundary.feeds] == [2, 1]
    for actual, before in zip(boundary.feeds, expected):
        for name in NAMES:
            dtype = np.int32 if boundary.input_types[name] == "tensor(int32)" else np.int64
            assert actual[name].dtype == dtype
            np.testing.assert_array_equal(actual[name], before[name])


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("value,source,target", [
    (2**31, np.int64, "tensor(int32)"),
    (-2**31 - 1, np.int64, "tensor(int32)"),
    (2**32 - 1, np.uint32, "tensor(int32)"),
    (2**64 - 1, np.uint64, "tensor(int32)"),
    (2**63, np.uint64, "tensor(int64)"),
])
def test_out_of_target_range_never_runs(boundary, monkeypatch, name, value, source, target):
    boundary.input_names = NAMES
    boundary.input_types[name] = target

    def transform(feed):
        feed[name] = np.array([[0, value]], dtype=source)
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    with pytest.raises(ValueError, match="outside the int(32|64) range"):
        router_for(boundary, "onnx").predict_proba(["1 2"])
    assert boundary.feeds == []


@pytest.mark.parametrize("dtype", [np.int64, np.uint64])
def test_int32_max_is_preserved(boundary, monkeypatch, dtype):
    boundary.input_types = dict.fromkeys(NAMES, "tensor(int32)")
    boundary.input_names = NAMES
    expected = np.array([[0, 2**31 - 1]], dtype=dtype)

    def transform(feed):
        feed["input_ids"] = expected
        feed["token_type_ids"] = expected
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    router_for(boundary, "onnx").predict_proba(["1 2"])
    for name in ["input_ids", "token_type_ids"]:
        assert boundary.feeds[0][name].dtype == np.int32
        np.testing.assert_array_equal(boundary.feeds[0][name], expected)


@pytest.mark.parametrize("declared", [None, "", "tensor(float)", "tensor(uint32)",
                                      "tensor(int16)", "seq(tensor(int64))", 32])
def test_missing_or_unsupported_metadata_fails_closed(boundary, declared):
    boundary.input_types["input_ids"] = declared
    router = router_for(boundary, "onnx")
    with pytest.raises(RuntimeError, match="input_ids.*dtype metadata"):
        router.predict_proba(["1 2"])
    assert not router.is_loaded
    assert boundary.feeds == []
    assert boundary.token_calls == []


def test_absent_type_attribute_fails_closed(boundary, monkeypatch):
    session = sys.modules["onnxruntime"].InferenceSession
    monkeypatch.setattr(session, "get_inputs", lambda self: [SimpleNamespace(name="input_ids")])
    with pytest.raises(RuntimeError, match="input_ids.*dtype metadata"):
        router_for(boundary, "onnx").predict_proba(["1 2"])
    assert boundary.feeds == []


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("bad,reason", BAD_INPUTS)
def test_int32_keeps_existing_input_guards(boundary, monkeypatch, name, bad, reason):
    boundary.input_names = [n for n in NAMES if n != name] + [name]
    boundary.input_types = dict.fromkeys(NAMES, "tensor(int32)")

    def transform(feed):
        feed[name] = bad
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    with pytest.raises(ValueError, match=reason.replace("int64 range", "int32 range")):
        router_for(boundary, "onnx").predict_proba(["1 2"])
    assert boundary.feeds == []


@pytest.mark.parametrize("name,values,reason", [
    ("input_ids", [[0, -1]], "non-negative"),
    ("token_type_ids", [[-1, 0]], "non-negative"),
    ("attention_mask", [[1, 2]], "only 0 or 1"),
    ("attention_mask", [[1, -1]], "only 0 or 1"),
    ("attention_mask", [[0, 0]], "at least one token"),
])
def test_int32_keeps_token_and_mask_domains(boundary, monkeypatch, name, values, reason):
    boundary.input_names = NAMES
    boundary.input_types = dict.fromkeys(NAMES, "tensor(int32)")

    def transform(feed):
        feed[name] = np.array(values, dtype=np.int64)
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    with pytest.raises(ValueError, match=reason):
        router_for(boundary, "onnx").predict_proba(["1 2"])
    assert boundary.feeds == []
