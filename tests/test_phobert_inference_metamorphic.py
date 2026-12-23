"""Cross-invocation inference invariants using synthetic, content-keyed logits only."""
import builtins
from unittest.mock import Mock

import numpy as np
import pytest

from src.routers.phobert import PhoBERTRouter


QUESTIONS = (
    r"Học sinh xét $x^2 + \frac{1}{y}$ với số thực",
    "Học sinh xét hình vuông có cạnh 3m²",
    "Học sinh xét x∈ℝ và góc α ≤ π",
    r"Học sinh xét \(a_1 \neq a_2\) trong dãy",
    "Học sinh xét tập hợp rỗng ∅",
)
LOGITS = np.array([
    [2.0, 1.0, 3.0], [-3.0, -1.0, -2.0], [1.0, -2.0, 0.5],
    [-0.5, 2.0, -1.0], [0.0, -0.25, 1.5],
])


def segment(prose):
    """Deterministic toy segmenter, not a real Vietnamese tokenizer."""
    return prose.replace("Học sinh", "Học_sinh")


def content_logits(batch):
    # Independent lookup keys, not generated through production preprocessing.
    lookup = {segment(text): row for text, row in zip(QUESTIONS, LOGITS)}
    return np.asarray([lookup[text] for text in batch], dtype=float).copy()


def make_router(logits_fn=content_logits, **kwargs):
    return PhoBERTRouter(
        logits_fn=logits_fn, segmenter=segment, device="cpu", **kwargs,
    )


@pytest.fixture(autouse=True)
def forbid_real_backend(monkeypatch):
    """Fail closed if these tests accidentally start loading optional ML packages."""
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.split(".")[0] in {
            "torch", "transformers", "pyvi", "onnxruntime", "huggingface_hub",
        }:
            raise AssertionError(f"Optional backend import forbidden: {name}")
        return original_import(name, *args, **kwargs)

    def forbidden_load(self):
        raise AssertionError("Checkpoint loading forbidden")

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    monkeypatch.setattr(PhoBERTRouter, "_load_local_checkpoint", forbidden_load)


@pytest.mark.parametrize("batch_size", [1, 2, 20])
@pytest.mark.parametrize("permutation", [
    [4, 3, 2, 1, 0], [2, 0, 4, 1, 3], [1, 4, 0, 3, 2],
])
def test_permutation_inverse_preserves_scores_across_calls(batch_size, permutation):
    router = make_router(batch_size=batch_size, temperature=1.7)
    baseline = router.predict_proba(QUESTIONS)
    snapshot = baseline.copy()
    for _ in range(2):
        shuffled = router.predict_proba([QUESTIONS[i] for i in permutation])
        np.testing.assert_array_equal(shuffled[np.argsort(permutation)], snapshot)
    np.testing.assert_array_equal(router.predict_proba(QUESTIONS), snapshot)
    np.testing.assert_array_equal(baseline, snapshot)


def test_batch_resize_and_nonadjacent_duplicates_preserve_scores():
    router = make_router(batch_size=2)
    # Duplicate pairs span batch boundaries for sizes 1 and 2.
    indices = [2, 0, 4, 2, 1, 3, 0]
    questions = [QUESTIONS[i] for i in indices]
    expected = make_router(batch_size=20).predict_proba(QUESTIONS)[indices]
    for batch_size in [1, 2, 20, 2, 1]:
        router.batch_size = batch_size
        actual = router.predict_proba(questions)
        np.testing.assert_array_equal(actual, expected)
        np.testing.assert_array_equal(actual[0], actual[3])
        np.testing.assert_array_equal(actual[1], actual[6])


@pytest.mark.parametrize("head", [0, 1, 2])
def test_changing_one_head_does_not_renormalize_other_heads(head):
    baseline = make_router(batch_size=2, temperature=2).predict_proba(QUESTIONS)

    def perturb(batch):
        logits = content_logits(batch)
        logits[:, head] += 0.75
        return logits

    actual = make_router(perturb, batch_size=2, temperature=2).predict_proba(QUESTIONS)
    other_heads = [column for column in range(3) if column != head]
    np.testing.assert_array_equal(actual[:, other_heads], baseline[:, other_heads])
    assert np.all(actual[:, head] > baseline[:, head])
    expected = 1 / (1 + np.exp(-LOGITS / 2))
    np.testing.assert_allclose(baseline, expected, rtol=1e-15)
    assert np.all(baseline[0] > 0.5)  # all three tiers may be correct
    assert np.all(baseline[1] < 0.5)  # none may be correct
    assert not np.isclose(baseline[0].sum(), 1.0)


@pytest.mark.parametrize("fault", ["shape", "nan", "inf", "negative_inf"])
def test_later_batch_failure_does_not_poison_next_invocation(fault):
    state = {"armed": False, "batch_number": 0}
    calls = []

    def occasionally_invalid(batch):
        calls.append(list(batch))
        logits = content_logits(batch)
        if state["armed"]:
            state["batch_number"] += 1
            if state["batch_number"] == 2:
                state["armed"] = False  # backend is healthy on the next call
                if fault == "shape":
                    return logits[:, :2]
                logits[0, 1] = {"nan": np.nan, "inf": np.inf,
                                "negative_inf": -np.inf}[fault]
        return logits

    router = make_router(occasionally_invalid, batch_size=2, temperature=1.3)
    previous = router.predict_proba(QUESTIONS[:1])
    snapshot = previous.copy()
    calls.clear()
    state["armed"] = True
    message = "shape" if fault == "shape" else "finite real"
    with pytest.raises(ValueError, match=message):
        router.predict_proba(QUESTIONS)
    # One successful batch precedes the fault; the final batch is never evaluated.
    assert calls == [[segment(text) for text in QUESTIONS[:2]],
                     [segment(text) for text in QUESTIONS[2:4]]]
    recovery_questions = [QUESTIONS[4], QUESTIONS[0], QUESTIONS[2]]
    calls.clear()
    recovered = router.predict_proba(recovery_questions)
    fresh = make_router(batch_size=2, temperature=1.3).predict_proba(recovery_questions)
    assert recovered.shape == (3, 3)
    np.testing.assert_array_equal(recovered, fresh)
    assert calls == [[segment(text) for text in recovery_questions[:2]],
                     [segment(recovery_questions[2])]]
    np.testing.assert_array_equal(previous, snapshot)
    np.testing.assert_array_equal(
        router.predict_proba(QUESTIONS),
        make_router(batch_size=2, temperature=1.3).predict_proba(QUESTIONS),
    )


@pytest.mark.parametrize("already_used", [False, True])
def test_empty_input_skips_logits_and_preserves_subsequent_inference(already_used):
    spy = Mock(side_effect=content_logits)
    router = make_router(spy, batch_size=2)
    if already_used:
        router.predict_proba(QUESTIONS)
    spy.reset_mock()
    for _ in range(2):
        empty = router.predict_proba([])
        assert empty.shape == (0, 3)
        assert empty.dtype.kind == "f"
    spy.assert_not_called()
    actual = router.predict_proba(QUESTIONS)
    assert spy.call_count == 3
    np.testing.assert_array_equal(actual, make_router(batch_size=2).predict_proba(QUESTIONS))
