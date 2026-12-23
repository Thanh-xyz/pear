"""Non-negative ONNX token IDs: fake tokenizer/session, no model or network."""
import numpy as np
import pytest

from test_phobert_onnx_input_validation import replace_tokenizer_output
from test_phobert_tokenizer_boundary import boundary, router_for


@pytest.mark.parametrize("name", ["input_ids", "token_type_ids"])
@pytest.mark.parametrize("padding_only", [False, True], ids=["attended", "padding-only"])
@pytest.mark.parametrize("negative", [-1, -(2**63)], ids=["minus-one", "int64-min"])
def test_negative_ids_fail_before_run_and_same_session_recovers(
    boundary, monkeypatch, name, padding_only, negative,
):
    boundary.input_names = ["input_ids", "attention_mask", "token_type_ids"]
    invalid = True

    def transform(feed):
        if invalid:
            feed[name] = feed[name].astype(np.int64)
            row, col = (1, 1) if padding_only else (0, 0)
            assert feed["attention_mask"][row, col] == (0 if padding_only else 1)
            feed[name][row, col] = negative
        return feed

    replace_tokenizer_output(monkeypatch, transform)
    router = router_for(boundary, "onnx")
    with pytest.raises(ValueError, match=rf"{name}.*non-negative"):
        router.predict_proba(["0 2", "3"])
    assert len(boundary.feeds) == 0  # Fake session.run records every invocation.
    invalid = False
    assert router.predict_proba(["0 2", "3"]).shape == (2, 3)
    assert len(boundary.feeds) == 1
    assert len(boundary.pretrained) == 1  # No reload required after rejection.
    np.testing.assert_array_equal(boundary.feeds[0]["input_ids"], [[0, 2], [3, 0]])


@pytest.mark.parametrize("invalid", [True, False], ids=["negative", "zero-and-positive"])
def test_input_ids_only_model(boundary, invalid):
    boundary.input_names = ["input_ids"]
    router = router_for(boundary, "onnx")
    if invalid:
        with pytest.raises(ValueError, match="input_ids.*non-negative"):
            router.predict_proba(["0 -1"])
        assert len(boundary.feeds) == 0
    assert router.predict_proba(["0 2"]).shape == (1, 3)
    assert len(boundary.feeds) == 1
    assert set(boundary.feeds[0]) == {"input_ids"}
    np.testing.assert_array_equal(boundary.feeds[0]["input_ids"], [[0, 2]])
