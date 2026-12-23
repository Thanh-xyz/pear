"""Mask-sensitive CPU loader regression; synthetic runtimes, never a checkpoint."""
import sys

import numpy as np
import pytest

from test_phobert_tokenizer_boundary import boundary, router_for


PAD = 17  # Deliberately nonzero: summing padded ids must change the oracle.
QUESTIONS = ["1 2", "1 2 3 4 5 6", "2", "4 5 6 7", "1 2"]


def sum_logits(sums):
    sums = np.asarray(sums, dtype=float)
    return np.column_stack(((sums - 10) / 4, (10 - sums) / 4,
                            np.full_like(sums, -1)))


def expected_scores(questions):
    # Independent of tokenizer padding, backend feed and production sigmoid.
    sums = [sum(map(int, text.split())) for text in questions]
    return 1 / (1 + np.exp(-sum_logits(sums) / 1.3))


@pytest.fixture
def masked_boundary(boundary, monkeypatch):
    """Reuse AP180's import/network guards, replace its mask-blind oracle."""
    state = boundary
    state.encoded = []
    state.mask_fault = None
    tokenizer = sys.modules["transformers"].AutoTokenizer
    original = tokenizer.__call__

    def encode(self, batch, **kwargs):
        feed = original(self, batch, **kwargs)
        tensor_type = type(feed["input_ids"])
        arrays = {name: (value.values.copy() if hasattr(value, "values")
                         else value.copy()) for name, value in feed.items()}
        arrays["input_ids"][arrays["attention_mask"] == 0] = PAD
        state.encoded.append({name: value.copy() for name, value in arrays.items()})
        if kwargs["return_tensors"] == "pt":
            return {name: tensor_type(value) for name, value in arrays.items()}
        return arrays

    def compute(feed):
        arrays = {name: (value.values.copy() if hasattr(value, "values")
                         else value.copy()) for name, value in feed.items()}
        # Missing masks deliberately degrade to an unmasked model rather than
        # raising KeyError: a loader omission must fail the numerical invariant.
        if state.mask_fault == "drop":
            arrays.pop("attention_mask", None)
        elif state.mask_fault == "ones":
            arrays["attention_mask"] = np.ones_like(arrays["input_ids"])
        state.feeds.append(arrays)
        mask = arrays.get("attention_mask", np.ones_like(arrays["input_ids"]))
        return sum_logits((arrays["input_ids"] * mask).sum(axis=1))

    def model_call(self, **feed):
        assert state.inference
        assert state.model_events == ["to", "eval"]
        tensor_type = type(feed["input_ids"])
        return type("Output", (), {"logits": tensor_type(compute(feed))})()

    def session_run(self, outputs, feed):
        assert outputs is None
        return [compute(feed)]

    monkeypatch.setattr(tokenizer, "__call__", encode)
    monkeypatch.setattr(sys.modules["transformers"].AutoModelForSequenceClassification,
                        "__call__", model_call)
    monkeypatch.setattr(sys.modules["onnxruntime"].InferenceSession, "run", session_run)
    return state


def make_router(state, backend):
    state.input_names = ["attention_mask", "input_ids"]
    router = router_for(state, backend, batch_size=8)
    router.temperature = 1.3
    assert not router.is_loaded  # No injected logits_fn; lazy-load real closure.
    return router


@pytest.mark.parametrize("backend", ["pytorch", "onnx"])
def test_mask_preserves_scores_and_routes_across_padding_and_batch_sizes(masked_boundary, backend):
    state = masked_boundary
    router = make_router(state, backend)
    solo = router.predict_proba(QUESTIONS[:1])
    np.testing.assert_allclose(solo, expected_scores(QUESTIONS[:1]), rtol=1e-14)
    assert state.feeds[-1]["input_ids"].shape == (1, 2)
    assert router.route(QUESTIONS[:1], threshold=0.5) == [1]

    paired = router.predict_proba(QUESTIONS[:2])
    np.testing.assert_array_equal(paired[0], solo[0])
    assert state.feeds[-1]["input_ids"].shape == (2, 6)
    np.testing.assert_array_equal(state.feeds[-1]["input_ids"][0], [1, 2, PAD, PAD, PAD, PAD])
    np.testing.assert_array_equal(state.feeds[-1]["attention_mask"][0], [1, 1, 0, 0, 0, 0])
    assert router.route(QUESTIONS[:2], threshold=0.5) == [1, 0]

    for batch_size, lengths in [(1, [1, 1, 1, 1, 1]), (2, [2, 2, 1]),
                                (3, [3, 2]), (8, [5])]:
        router.batch_size = batch_size
        start = len(state.feeds)
        actual = router.predict_proba(QUESTIONS)
        np.testing.assert_allclose(actual, expected_scores(QUESTIONS), rtol=1e-14)
        np.testing.assert_array_equal(actual[0], solo[0])
        np.testing.assert_array_equal(actual[-1], solo[0])
        assert [len(feed["input_ids"]) for feed in state.feeds[start:]] == lengths
        assert router.route(QUESTIONS, threshold=0.5) == [1, 0, 1, 0, 1]

    assert len(state.feeds) == len(state.encoded)
    assert any(np.any(feed["attention_mask"] == 0) for feed in state.feeds)
    for encoded, feed in zip(state.encoded, state.feeds):
        for name in ["input_ids", "attention_mask"]:
            np.testing.assert_array_equal(feed[name], encoded[name])
        assert np.all(feed["input_ids"][feed["attention_mask"] == 0] == PAD)
        assert np.any(feed["attention_mask"] == 1)


@pytest.mark.parametrize("backend", ["pytorch", "onnx"])
@pytest.mark.parametrize("fault", ["drop", "ones"])
def test_negative_control_unmasked_backend_breaks_same_fixture(masked_boundary, backend, fault):
    state = masked_boundary
    router = make_router(state, backend)
    masked = router.predict_proba(QUESTIONS[:2])
    feed = state.feeds[-1]
    unmasked_logits = sum_logits(feed["input_ids"].sum(axis=1))
    masked_logits = sum_logits((feed["input_ids"] * feed["attention_mask"]).sum(axis=1))
    assert not np.array_equal(unmasked_logits[0], masked_logits[0])
    np.testing.assert_array_equal(unmasked_logits[1], masked_logits[1])

    # Test-only fault at the consumer boundary: never modify production files.
    state.mask_fault = fault
    alone = router.predict_proba(QUESTIONS[:1])
    together = router.predict_proba(QUESTIONS[:2])
    np.testing.assert_array_equal(alone[0], masked[0])
    with pytest.raises(AssertionError):
        np.testing.assert_allclose(together[0], alone[0], rtol=1e-14)
    assert router.route(QUESTIONS[:1], threshold=0.5) == [1]
    assert router.route(QUESTIONS[:2], threshold=0.5) == [0, 0]
    np.testing.assert_array_equal(together[1], masked[1])
