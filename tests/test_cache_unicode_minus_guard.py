"""Offline lexical-sign regressions through the public cache put/get API."""
import numpy as np
import pytest

from src.cache import SemanticCache, extract_number_signature


@pytest.fixture
def encoder():
    calls = []

    def encode(text):
        calls.append(text)
        return np.array([1.0, 0.0])

    encode.calls = calls
    return encode


@pytest.mark.parametrize("negative,positive,signature", [
    ("−2", "2", "−2"),
    ("−2.5", "2.5", "−2.5"),
    ("−2,5", "2,5", "−2.5"),
    ("-2", "2", "-2"),
    ("-2.5", "2.5", "-2.5"),
    ("-2,5", "2,5", "-2.5"),
])
@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("guard", [False, True])
def test_sign_change_with_identical_vectors(encoder, negative, positive, signature,
                                          reverse, guard):
    before, after = f"Tính {negative} + 3", f"Tính {positive} + 3"
    if reverse:
        before, after = after, before
    cache = SemanticCache(encoder=encoder, require_same_numbers=guard)
    entry = cache.put(before, "Đáp án nguyên văn: −2,5", tier="local")
    expected = (positive.replace(",", "."), "3") if reverse else (signature, "3")
    assert entry.numbers == expected
    result = cache.get(after)
    assert encoder.calls == [before, after]
    assert result.similarity == pytest.approx(1.0)
    assert result.hit is (not guard)
    assert result.rejected_number_mismatch is guard
    assert result.match_type == (None if guard else "semantic")
    assert result.entry is (None if guard else entry)


@pytest.mark.parametrize("sign", ["−", "-"])
def test_exact_hit_preserves_payload_and_skips_encoder(encoder, sign):
    question = f"  Tính X = {sign}2,5 + 3\n"
    answer = "  Đáp án: −2,5; không đổi - thành −.\n"
    cache = SemanticCache(encoder=encoder)
    entry = cache.put(question, answer, tier="local")
    result = cache.get(question)
    assert result.hit and result.match_type == "exact"
    assert encoder.calls == [question]
    assert result.entry is entry
    assert entry.question == question
    assert entry.answer == answer
    assert entry.numbers == (f"{sign}2.5", "3")
    # The existing whitespace-only exact key is unchanged.
    assert cache.get(f"Tính X = {sign}2,5 + 3").match_type == "exact"
    assert encoder.calls == [question]


def test_ascii_and_unicode_minus_remain_distinct_not_exact_aliases(encoder):
    cache = SemanticCache(encoder=encoder)
    unicode_entry = cache.put("Tính −2", "Unicode −2", tier="local")
    result = cache.get("Tính -2")
    assert not result.hit and result.rejected_number_mismatch
    ascii_entry = cache.put("Tính -2", "ASCII -2", tier="local")
    assert len(cache) == 2
    calls_before_exact = len(encoder.calls)
    assert cache.get("Tính −2").entry is unicode_entry
    assert cache.get("Tính -2").entry is ascii_entry
    assert len(encoder.calls) == calls_before_exact


def test_multiple_numbers_preserve_order_through_public_api(encoder):
    cache = SemanticCache(encoder=encoder)
    entry = cache.put("Tính −2 + 7 + -3,5 + −4.25", "nguyên văn", tier="local")
    assert entry.numbers == ("−2", "7", "-3.5", "−4.25")
    same = cache.get("Hãy tính −2 + 7 + -3.5 + −4.25")
    assert same.hit and same.match_type == "semantic"
    reordered = cache.get("Tính 7 + −2 + -3,5 + −4.25")
    assert not reordered.hit and reordered.rejected_number_mismatch


def test_lexical_boundary_is_not_expression_equivalence():
    assert extract_number_signature("−2 -2 –2 —2 －2") == ("−2", "-2", "2", "2", "2")
    assert extract_number_signature("− 2") == ("2",)
    # Adjacency only: binary subtraction is neither classified nor evaluated.
    assert extract_number_signature("5−2") == ("5", "−2")
    assert extract_number_signature("5 − 2") == ("5", "2")
    assert extract_number_signature("5−2") != extract_number_signature("3")
