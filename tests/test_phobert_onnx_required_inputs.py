"""Semantic graph preflight with fake CPU sessions and forbidden network access."""
import numpy as np
import pytest

from test_phobert_tokenizer_boundary import boundary, router_for


@pytest.mark.parametrize("names", [
    [], ["attention_mask"], ["token_type_ids"],
    ["attention_mask", "token_type_ids"],
    ["token_type_ids", "attention_mask"],
])
def test_missing_input_ids_fails_before_dispatch_and_same_router_recovers(boundary, names):
    boundary.input_names = names
    router = router_for(boundary, "onnx")
    # Repeated failures must not publish or retain an invalid loader closure.
    for _ in range(2):
        with pytest.raises(RuntimeError, match="missing required input 'input_ids'") as caught:
            router.predict_proba(["1 2"])
        assert "model.onnx" in str(caught.value)
        assert not router.is_loaded
        assert router._logits_fn is None
        assert router.checkpoint_metadata == {}
        assert boundary.token_calls == []
        assert boundary.feeds == []

    boundary.input_names = ["input_ids"]
    actual = router.predict_proba(["1 2"])
    assert router.is_loaded
    assert len(boundary.token_calls) == len(boundary.feeds) == 1
    assert list(boundary.feeds[0]) == ["input_ids"]
    np.testing.assert_array_equal(boundary.feeds[0]["input_ids"], [[1, 2]])
    np.testing.assert_allclose(actual, 1 / (1 + np.exp(-np.array([[.1, .2, .03]]))))


@pytest.mark.parametrize("names", [
    ["input_ids"],
    ["input_ids", "attention_mask"],
    ["token_type_ids", "input_ids"],
    ["token_type_ids", "attention_mask", "input_ids"],
])
@pytest.mark.parametrize("declared,dtype", [
    ("tensor(int32)", np.int32), ("tensor(int64)", np.int64),
])
def test_only_graph_declared_inputs_are_required_and_fed(boundary, monkeypatch, names, declared, dtype):
    boundary.input_names = names
    boundary.input_types = dict.fromkeys(names, declared)
    # Remove optional tokenizer outputs when absent from the graph. In the
    # minimal graph case the tokenizer returns input_ids alone, not extra keys.
    import sys
    tokenizer = sys.modules["transformers"].AutoTokenizer
    original = tokenizer.__call__

    def encode(self, *args, **kwargs):
        encoded = original(self, *args, **kwargs)
        return {name: encoded[name] for name in names}

    monkeypatch.setattr(tokenizer, "__call__", encode)
    router = router_for(boundary, "onnx")
    actual = router.predict_proba(["1 2", "3"])
    assert router.is_loaded
    assert len(boundary.token_calls) == 1
    feed, = boundary.feeds
    assert list(feed) == names
    expected = {"input_ids": [[1, 2], [3, 0]],
                "attention_mask": [[1, 1], [1, 0]],
                "token_type_ids": [[0, 0], [0, 0]]}
    for name in names:
        assert feed[name].dtype == np.dtype(dtype)
        np.testing.assert_array_equal(feed[name], expected[name])
    np.testing.assert_allclose(
        actual, 1 / (1 + np.exp(-np.array([[.1, .2, .03], [.3, .1, .03]]))),
    )
