"""Offline segmenter output contract: no tokenizer, checkpoint or model runtime."""
import sys
from unittest.mock import Mock, call

import numpy as np
import pytest

from src.routers.phobert import PhoBERTRouter, segment_vietnamese_for_phobert


BAD_OUTPUTS = [None, 42, 1.5, [], b"prose", "", " \t\n\u2003"]


@pytest.mark.parametrize("output", BAD_OUTPUTS)
def test_invalid_output_has_explicit_contract_error(output):
    error = ValueError if isinstance(output, str) else TypeError
    with pytest.raises(error, match="segmenter output must be a nonempty string"):
        segment_vietnamese_for_phobert("Học sinh", segmenter=lambda _: output)


@pytest.mark.parametrize("output", BAD_OUTPUTS)
@pytest.mark.parametrize("completed_batches", [0, 1])
def test_entire_invalid_batch_is_rejected_before_logits(output, completed_batches, monkeypatch):
    logits = Mock(side_effect=lambda batch: np.zeros((len(batch), 3)))
    segmenter = Mock(side_effect=["Hợp_lệ"] * (completed_batches * 2 + 1) + [output])
    router = PhoBERTRouter(segmenter=segmenter, logits_fn=logits, batch_size=2)
    monkeypatch.setattr(router, "_load_local_checkpoint", Mock(side_effect=AssertionError("no load")))
    error = ValueError if isinstance(output, str) else TypeError
    with pytest.raises(error, match="segmenter output must be a nonempty string"):
        router.predict_proba(["Học sinh"] * (completed_batches * 2 + 2))
    assert logits.call_args_list == [call(["Hợp_lệ", "Hợp_lệ"])] * completed_batches
    router._load_local_checkpoint.assert_not_called()


@pytest.mark.parametrize("through_router", [False, True])
def test_segmenter_exception_propagates_unchanged(through_router):
    original = RuntimeError("custom segmenter failure")
    segmenter = Mock(side_effect=original)
    logits = Mock()
    with pytest.raises(RuntimeError) as caught:
        if through_router:
            PhoBERTRouter(segmenter=segmenter, logits_fn=logits).predict_proba(["Học sinh"])
        else:
            segment_vietnamese_for_phobert("Học sinh", segmenter=segmenter)
    assert caught.value is original
    logits.assert_not_called()


@pytest.mark.parametrize("formula", [
    r"$x^2  + \frac{1}{y}$", r"$$a  + b$$", r"\(x  + y\)",
    r"\[x  + y\]", r"\begin{align}x &= a  + b\end{align}",
    r"\frac{a + \sqrt{b}}{c}", "3,14", "2.5", "x^2", r"\$5",
])
def test_valid_strings_preserve_protected_regions_and_joining(formula):
    segmenter = Mock(side_effect=lambda text: "  " + text.replace(" ", "_") + "\n")
    logits = Mock(return_value=np.zeros((1, 3)))
    router = PhoBERTRouter(segmenter=segmenter, logits_fn=logits)
    actual = router.predict_proba([f"Học sinh tính {formula} bằng bao nhiêu"])
    logits.assert_called_once_with([f"Học_sinh_tính {formula} bằng_bao_nhiêu"])
    assert segmenter.call_args_list == [call("Học sinh tính"), call("bằng bao nhiêu")]
    np.testing.assert_array_equal(actual, [[0.5, 0.5, 0.5]])


def test_math_only_and_empty_spans_do_not_invoke_segmenter():
    segmenter = Mock(side_effect=AssertionError("no prose"))
    for text, expected in [(r"$x  + y$", r"$x  + y$"), ("3,14", "3,14"), (" \t", ""), ("", "")]:
        assert segment_vietnamese_for_phobert(text, segmenter=segmenter) == expected
    segmenter.assert_not_called()


def test_disabled_segmentation_keeps_original_input():
    segmenter = Mock(return_value=None)
    logits = Mock(return_value=np.zeros((1, 3)))
    text = "Học  sinh $x  + y$"
    router = PhoBERTRouter(word_segment=False, segmenter=segmenter, logits_fn=logits)
    router.predict_proba([text])
    logits.assert_called_once_with([text])
    segmenter.assert_not_called()


def test_no_available_segmenter_keeps_existing_whitespace_normalization(monkeypatch):
    monkeypatch.setitem(sys.modules, "pyvi", None)
    assert segment_vietnamese_for_phobert(" Học  sinh $x  + y$ \n và 3,14 ") == "Học sinh $x  + y$ và 3,14"
