"""AP141: attached-digit regressions with identical synthetic embeddings only."""
import pytest

from src.cache import SemanticCache, extract_number_signature, normalize_math_text


PAIRS = [
    ("x2", "x3", ("2",), ("3",)),
    ("a_2", "a_3", ("2",), ("3",)),
    ("2x", "3x", ("2",), ("3",)),
    ("12cm", "13cm", ("12",), ("13",)),
    ("x12", "x13", ("12",), ("13",)),
    # Same suffix: catches the old regex matching only the final digit.
    ("x12", "x22", ("12",), ("22",)),
    ("a_12", "a_22", ("12",), ("22",)),
    ("x123", "x223", ("123",), ("223",)),
]


def identical_encoder(_):
    return [1.0, 0.0]


@pytest.mark.parametrize("before,after,left,right", PAIRS)
def test_attached_number_guard_at_identical_cosine(before, after, left, right):
    assert extract_number_signature(before) == left
    assert extract_number_signature(after) == right
    cache = SemanticCache(require_same_numbers=True, encoder=identical_encoder)
    assert cache.threshold == 0.95
    entry = cache.put(before, "synthetic-stored-answer", "local")
    result = cache.get(after)
    assert not result.hit
    assert result.entry is None
    assert result.match_type is None
    assert result.similarity == pytest.approx(1.0)
    assert result.rejected_number_mismatch
    assert cache.number_mismatch_rejections == 1

    # The unchanged normalized question retains the exact fast path.
    exact = cache.get(f"  {before.upper()}  ")
    assert exact.hit and exact.match_type == "exact"
    assert exact.entry is entry
    # Same digits in a paraphrase remain eligible for semantic lookup.
    semantic = cache.get(f"Tính {before}")
    assert semantic.hit and semantic.match_type == "semantic"
    assert semantic.entry is entry


@pytest.mark.parametrize("before,after,left,right", PAIRS)
def test_synthetic_guard_off_control(before, after, left, right):
    cache = SemanticCache(require_same_numbers=False, encoder=identical_encoder)
    entry = cache.put(before, "synthetic-risk-demonstration-only", "local")
    result = cache.get(after)
    assert result.hit and result.match_type == "semantic"
    assert result.similarity == pytest.approx(1.0)
    assert result.entry is entry
    assert not result.rejected_number_mismatch


@pytest.mark.parametrize("text,signature", [
    ("x12,5cm", ("12.5",)),
    ("x12.5cm", ("12.5",)),
    ("a_-12", ("-12",)),
    ("-12cm", ("-12",)),
    ("x1/2", ("1", "2")),
    (r"x_{12} + \frac{1}{2} = -3", ("12", "1", "2", "-3")),
    ("x12y34", ("12", "34")),
])
def test_attached_digit_lexical_policy(text, signature):
    assert extract_number_signature(text) == signature
    assert normalize_math_text(f"  {text}  ") == text.lower()
