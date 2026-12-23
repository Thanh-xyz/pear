"""Sequence bounds at the real ONNX loader, with fake CPU backend only."""
import numpy as np
import pytest

from test_phobert_tokenizer_boundary import boundary, router_for
from test_phobert_onnx_input_validation import replace_tokenizer_output


NAMES = ["input_ids", "attention_mask", "token_type_ids"]


@pytest.mark.parametrize("max_length", [8, 11])
@pytest.mark.parametrize("dtype", [np.int32, np.int64])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("target", [None, *NAMES])
def test_oversized_tensor_fails_before_run_and_recovers(
    boundary, monkeypatch, max_length, dtype, reverse, target,
):
    boundary.input_names = NAMES[::-1] if reverse else NAMES[:]
    boundary.input_types = dict.fromkeys(NAMES, f"tensor({np.dtype(dtype).name})")
    invalid = True

    def transform(feed):
        if invalid:
            for name in (NAMES if target is None else [target]):
                # All values are domain-valid. target=None also keeps every
                # shape identical, isolating the sequence-length guard.
                feed[name] = np.ones((2, max_length + 1), dtype=dtype)
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    router = router_for(boundary, "onnx", max_length=max_length)
    with pytest.raises(ValueError, match=f"token length {max_length + 1} exceeds max_length={max_length}") as error:
        router.predict_proba(["1 2", "3 4"])
    assert (target or boundary.input_names[0]) in str(error.value)
    assert boundary.feeds == []
    invalid = False
    assert router.predict_proba(["1 2", "3 4"]).shape == (2, 3)
    assert len(boundary.feeds) == 1


@pytest.mark.parametrize("max_length", [8, 11])
@pytest.mark.parametrize("width_offset", [-1, 0])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("types", [
    ["tensor(int32)"] * 3,
    ["tensor(int64)"] * 3,
    ["tensor(int32)", "tensor(int64)", "tensor(int32)"],
])
def test_valid_width_preserves_values_dtypes_rows_and_short_batch(
    boundary, monkeypatch, max_length, width_offset, reverse, types,
):
    boundary.input_names = NAMES[::-1] if reverse else NAMES[:]
    boundary.input_types = dict(zip(NAMES, types))
    before = []

    def transform(feed):
        before.append({name: value.copy() for name, value in feed.items()})
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    router = router_for(boundary, "onnx", max_length=max_length, batch_size=2)
    width = max_length + width_offset
    rows = [list(range(start, start + width)) for start in (1, 11, 21, 31, 41)]
    result = router.predict_proba([" ".join(map(str, row)) for row in rows])
    logits = np.array([[row[0] / 10, width / 10, sum(row) / 100] for row in rows])
    np.testing.assert_allclose(result, 1 / (1 + np.exp(-logits)), rtol=1e-14)
    assert [feed["input_ids"].shape for feed in boundary.feeds] == [(2, width), (2, width), (1, width)]
    for actual, expected in zip(boundary.feeds, before):
        assert list(actual) == boundary.input_names
        for name in NAMES:
            expected_dtype = np.int32 if boundary.input_types[name] == "tensor(int32)" else np.int64
            assert actual[name].dtype == expected_dtype
            np.testing.assert_array_equal(actual[name], expected[name])
