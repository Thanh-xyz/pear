"""Offline PyTorch tokenizer contracts using fake modules, never checkpoints."""
import sys

import numpy as np
import pytest

from test_phobert_tokenizer_boundary import boundary, router_for


BAD_VALUES = [
    pytest.param(np.array([[True, False]]), "integer dtype", id="bool"),
    pytest.param(np.array([[1.5, 2]]), "integer dtype", id="fractional"),
    pytest.param(np.array([[1., 2.]]), "integer dtype", id="integral-float"),
    pytest.param(np.array([[np.nan, np.inf]]), "integer dtype", id="nonfinite"),
    pytest.param(np.array([["1", "2"]]), "integer dtype", id="string"),
    pytest.param(np.array([[1, 2]], dtype=object), "integer dtype", id="object"),
    pytest.param(np.array([[1j, 2j]]), "integer dtype", id="complex"),
    pytest.param(np.array(1), "must have shape", id="scalar"),
    pytest.param(np.array([1, 2]), "must have shape", id="rank-one"),
    pytest.param(np.ones((1, 1, 2), dtype=int), "must have shape", id="rank-three"),
    pytest.param(np.ones((2, 2), dtype=int), "must have shape", id="wrong-batch"),
    pytest.param(np.ones((0, 2), dtype=int), "must have shape", id="empty-batch"),
    pytest.param(np.ones((1, 0), dtype=int), "must have shape", id="empty-tokens"),
    pytest.param(np.ones((1, 9), dtype=int), "exceeds max_length", id="too-long"),
]


def alter_output(monkeypatch, transform):
    tokenizer = sys.modules["transformers"].AutoTokenizer
    original = tokenizer.__call__

    def encoded(self, batch, **kwargs):
        return transform(original(self, batch, **kwargs))

    monkeypatch.setattr(tokenizer, "__call__", encoded)


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8"])
@pytest.mark.parametrize("name", ["input_ids", "attention_mask", "token_type_ids"])
@pytest.mark.parametrize("bad,reason", BAD_VALUES)
def test_invalid_tensor_before_forward_and_retry(boundary, monkeypatch, backend, name, bad, reason):
    invalid = True

    def transform(feed):
        if invalid:
            feed[name] = type(feed[name])(bad)
        return feed

    alter_output(monkeypatch, transform)
    router = router_for(boundary, backend)
    with pytest.raises(ValueError, match=reason) as error:
        router.predict_proba(["1 2"])
    assert name in str(error.value)
    assert not boundary.feeds
    assert not boundary.moves
    invalid = False
    assert router.predict_proba(["1 2"]).shape == (1, 3)
    assert len(boundary.feeds) == 1
    assert len(boundary.pretrained) == 2


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8"])
@pytest.mark.parametrize("name,bad,reason", [
    ("input_ids", None, "missing PyTorch input_ids"),
    ("input_ids", [[-1, 2]], "non-negative"),
    ("token_type_ids", [[0, -1]], "non-negative"),
    ("attention_mask", [[1, -1]], "only 0 or 1"),
    ("attention_mask", [[1, 2]], "only 0 or 1"),
    ("attention_mask", [[0, 0]], "at least one token"),
    ("attention_mask", [[1, 1, 1]], "does not match"),
    ("token_type_ids", [[0, 0, 0]], "does not match"),
])
def test_missing_shape_and_domain_contract_recovers(boundary, monkeypatch, backend, name, bad, reason):
    invalid = True

    def transform(feed):
        if invalid:
            if bad is None:
                del feed[name]
            else:
                feed[name] = type(feed[name])(np.array(bad, dtype=np.int64))
        return feed

    alter_output(monkeypatch, transform)
    router = router_for(boundary, backend)
    with pytest.raises((ValueError, RuntimeError), match=reason):
        router.predict_proba(["1 2"])
    assert not boundary.feeds
    invalid = False
    router.predict_proba(["1 2"])
    assert len(boundary.feeds) == 1


@pytest.mark.parametrize("backend", ["pytorch", "pytorch_int8"])
@pytest.mark.parametrize("dtype", [np.int32, np.int64])
def test_valid_tensors_unmodified_and_short_batch(boundary, monkeypatch, backend, dtype):
    before = []

    def transform(feed):
        result = {name: type(tensor)(tensor.values.astype(dtype)) for name, tensor in feed.items()}
        # No trustworthy vocabulary metadata: large nonnegative IDs are not capped.
        result["input_ids"].values[0, 0] = 1_000_000
        before.append({name: tensor.values.copy() for name, tensor in result.items()})
        return result

    alter_output(monkeypatch, transform)
    router = router_for(boundary, backend)
    assert router.predict_proba(["1 2", "3", "4 5"]).shape == (3, 3)
    assert [len(feed["input_ids"]) for feed in boundary.feeds] == [2, 1]
    for actual, expected in zip(boundary.feeds, before):
        for name in expected:
            assert actual[name].dtype == dtype
            np.testing.assert_array_equal(actual[name], expected[name])
