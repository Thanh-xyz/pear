"""Negative tests at the real ONNX loader, using only offline fake modules."""
import sys

import numpy as np
import pytest

from test_phobert_tokenizer_boundary import boundary, router_for


def replace_tokenizer_output(monkeypatch, transform):
    tokenizer = sys.modules["transformers"].AutoTokenizer
    original = tokenizer.__call__

    def encoded(self, batch, **kwargs):
        return transform(original(self, batch, **kwargs))

    monkeypatch.setattr(tokenizer, "__call__", encoded)


BAD_INPUTS = [
    pytest.param(np.array([[True, False]]), "integer dtype", id="bool"),
    pytest.param(np.array([[1.5, 2.0]]), "integer dtype", id="fractional"),
    pytest.param(np.array([[1.0, 2.0]]), "integer dtype", id="integral-float"),
    pytest.param(np.array([[np.nan, np.inf]]), "integer dtype", id="nonfinite"),
    pytest.param(np.array([["1", "2"]]), "integer dtype", id="string"),
    pytest.param(np.array([[b"1", b"2"]]), "integer dtype", id="bytes"),
    pytest.param(np.array([[1, 2]], dtype=object), "integer dtype", id="object"),
    pytest.param(np.array([[1 + 0j, 2 + 0j]]), "integer dtype", id="complex"),
    pytest.param(np.array([[0, 2**63]], dtype=np.uint64), "int64 range", id="uint64-overflow"),
    pytest.param(np.array([[0, 2**64 - 1]], dtype=np.uint64), "int64 range", id="uint64-max"),
    pytest.param(np.array(1), "must have shape", id="scalar"),
    pytest.param(np.array([1, 2]), "must have shape", id="rank-one"),
    pytest.param(np.ones((1, 1, 2), dtype=int), "must have shape", id="rank-three"),
    pytest.param(np.ones((2, 2), dtype=int), "must have shape", id="wrong-batch"),
    pytest.param(np.ones((0, 2), dtype=int), "must have shape", id="empty-batch"),
    pytest.param(np.ones((1, 0), dtype=int), "must have shape", id="empty-tokens"),
    pytest.param(np.ones((1, 3), dtype=int), "does not match", id="token-width"),
    pytest.param([[1], [2, 3]], "rectangular integer tensor", id="ragged"),
]


@pytest.mark.parametrize("name", ["input_ids", "attention_mask", "token_type_ids"])
@pytest.mark.parametrize("bad,reason", BAD_INPUTS)
def test_invalid_input_never_reaches_session_and_retry_recovers(boundary, monkeypatch, name, bad, reason):
    # Make the target last so the shape mismatch is tested for every input name.
    boundary.input_names = [n for n in ["input_ids", "attention_mask", "token_type_ids"] if n != name] + [name]
    invalid = True

    def transform(feed):
        if invalid:
            feed[name] = bad
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    router = router_for(boundary, "onnx")
    with pytest.raises(ValueError, match=reason) as error:
        router.predict_proba(["1 2"])
    assert name in str(error.value)
    assert boundary.feeds == []
    invalid = False
    assert router.predict_proba(["1 2"]).shape == (1, 3)
    assert len(boundary.feeds) == 1
    assert len(boundary.pretrained) == 1  # Loaded closure remains usable.


@pytest.mark.parametrize("dtype", [np.int8, np.int16, np.int32, np.int64,
                                   np.uint8, np.uint16, np.uint32, np.uint64])
@pytest.mark.parametrize("input_names", [["input_ids"], ["attention_mask", "input_ids"],
                                        ["token_type_ids", "input_ids", "attention_mask"]])
def test_integer_values_order_and_short_final_batch_are_preserved(boundary, monkeypatch, dtype, input_names):
    boundary.input_names = input_names
    expected = []

    def transform(feed):
        result = {name: values.astype(dtype) for name, values in feed.items()}
        # An unrequested malformed output must not be validated or forwarded.
        result["unrequested"] = np.array(["invalid"])
        expected.append({name: result[name].copy() for name in input_names})
        return result

    replace_tokenizer_output(monkeypatch, transform)
    router = router_for(boundary, "onnx")
    assert router.predict_proba(["1 2", "3", "4 5"]).shape == (3, 3)
    assert [len(feed["input_ids"]) for feed in boundary.feeds] == [2, 1]
    for actual, before in zip(boundary.feeds, expected):
        assert set(actual) == set(input_names)
        for name in input_names:
            assert actual[name].dtype == np.int64
            np.testing.assert_array_equal(actual[name], before[name])


@pytest.mark.parametrize("dtype,values", [
    (np.int64, [[0, 2**63 - 1]]),
    (np.uint64, [[0, 2**63 - 1]]),
])
def test_int64_boundary_values_are_not_changed(boundary, monkeypatch, dtype, values):
    expected = np.array(values, dtype=dtype)

    def transform(feed):
        feed["input_ids"] = expected
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    router = router_for(boundary, "onnx")
    router.predict_proba(["1 2"])
    np.testing.assert_array_equal(boundary.feeds[0]["input_ids"], expected)
