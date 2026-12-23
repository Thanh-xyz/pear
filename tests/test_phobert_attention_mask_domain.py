"""ONNX attention-mask domain contract, with fake runtimes and network guards."""
import numpy as np
import pytest

from test_phobert_onnx_input_validation import replace_tokenizer_output
from test_phobert_tokenizer_boundary import boundary, router_for


@pytest.mark.parametrize("mask", [
    pytest.param([[-1, 1], [1, 0]], id="negative"),
    pytest.param([[1, 0], [1, 2]], id="two"),
    pytest.param([[0, 0], [1, 0]], id="first-row-empty"),
    pytest.param([[1, 0], [0, 0]], id="second-row-empty"),
    pytest.param([[0, 0], [0, 0]], id="all-empty"),
])
def test_bad_mask_rejected_before_run_and_same_closure_recovers(boundary, monkeypatch, mask):
    invalid = True
    caller_mask = np.array(mask, dtype=np.int64)
    before = caller_mask.copy()

    def transform(feed):
        if invalid:
            feed["attention_mask"] = caller_mask
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    router = router_for(boundary, "onnx")
    with pytest.raises(ValueError, match="attention_mask"):
        router.predict_proba(["1 2", "3"])
    assert boundary.feeds == []
    np.testing.assert_array_equal(caller_mask, before)
    loaded_closure = router._logits_fn
    assert loaded_closure is not None
    invalid = False
    assert router.predict_proba(["1 2", "3"]).shape == (2, 3)
    assert len(boundary.feeds) == 1
    assert router._logits_fn is loaded_closure
    assert len(boundary.pretrained) == 1


@pytest.mark.parametrize("dtype", [np.int8, np.int16, np.int32, np.int64,
                                   np.uint8, np.uint16, np.uint32, np.uint64])
@pytest.mark.parametrize("padding", ["left", "right"])
def test_binary_masks_preserve_caller_arrays_and_short_batch(boundary, monkeypatch, dtype, padding):
    boundary.input_names = ["token_type_ids", "attention_mask", "input_ids"]
    supplied = []

    def transform(feed):
        arrays = {name: values.astype(dtype) for name, values in feed.items()}
        if padding == "left":
            arrays = {name: values[:, ::-1] for name, values in arrays.items()}
        # These inputs are integer tensors, NOT binary-mask domains.
        arrays["token_type_ids"][:] = 7
        snapshots = {name: values.copy() for name, values in arrays.items()}
        for values in arrays.values():
            values.flags.writeable = False
        supplied.append((arrays, snapshots))
        return arrays

    replace_tokenizer_output(monkeypatch, transform)
    router = router_for(boundary, "onnx", batch_size=2)
    scores = router.predict_proba(["2 3 4", "5", "6 7"])
    assert scores.shape == (3, 3)
    assert np.isfinite(scores).all()
    assert [feed["attention_mask"].shape for feed in boundary.feeds] == [(2, 3), (1, 2)]
    expected_row = [0, 0, 1] if padding == "left" else [1, 0, 0]
    np.testing.assert_array_equal(boundary.feeds[0]["attention_mask"][1], expected_row)
    for actual, (arrays, snapshots) in zip(boundary.feeds, supplied):
        for name, before in snapshots.items():
            assert actual[name].dtype == np.int64
            assert arrays[name].dtype == np.dtype(dtype)
            assert not arrays[name].flags.writeable
            np.testing.assert_array_equal(actual[name], before)
            np.testing.assert_array_equal(arrays[name], before)


@pytest.mark.parametrize("name", ["input_ids", "token_type_ids"])
def test_non_mask_inputs_keep_nonnegative_int64_domain(boundary, monkeypatch, name):
    boundary.input_names = ["input_ids", "attention_mask", "token_type_ids"]
    # Token IDs are non-negative, but unlike masks are not limited to {0, 1}.
    # Rejection of negative IDs is covered by test_phobert_negative_token_ids.py.
    expected = np.array([[0, 2**63 - 1]], dtype=np.int64)

    def transform(feed):
        feed[name] = expected
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    router = router_for(boundary, "onnx")
    assert router.predict_proba(["1 2"]).shape == (1, 3)
    np.testing.assert_array_equal(boundary.feeds[0][name], expected)
