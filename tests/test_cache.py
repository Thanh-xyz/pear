"""Unit tests for src/cache.py (Math-Safe Semantic Cache)."""
from __future__ import annotations

import numpy as np
import pytest

from src.cache import SemanticCache, extract_number_signature, normalize_math_text


def test_extract_number_signature_normalizes_decimal_comma():
    assert extract_number_signature("Tính 12,5 + 3.25 - 4") == ("12.5", "3.25", "4")
    assert normalize_math_text("  Tính   12 + 35 ") == "tính 12 + 35"


def test_exact_hit_and_semantic_paraphrase_hit():
    cache = SemanticCache(threshold=0.95, require_same_numbers=True)
    v1 = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    cache.put("Tính tổng 12 và 35", "Đáp án: 47", tier="local", embedding=v1)

    # Exact hit ignores whitespace, but preserves symbol/letter case.
    r_exact = cache.get("  Tính   tổng 12 và 35 ")
    assert r_exact.hit is True
    assert r_exact.match_type == "exact"
    assert r_exact.entry.answer == "Đáp án: 47"

    # Paraphrase with same numbers and cosine ~0.995
    v_para = np.array([0.995, 0.10, 0.0], dtype=np.float32)
    r_sem = cache.get("Hãy cộng 12 với 35 bằng bao nhiêu?", embedding=v_para)
    assert r_sem.hit is True
    assert r_sem.match_type == "semantic"
    assert r_sem.similarity > 0.99
    assert r_sem.entry.answer == "Đáp án: 47"


def test_math_safety_rejects_different_number_even_at_high_cosine():
    cache = SemanticCache(threshold=0.95, require_same_numbers=True)
    v1 = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    cache.put("Tính tổng 12 và 35", "Đáp án: 47", tier="local", embedding=v1)

    # Identical embedding (cosine = 1.0) but changed number 35 -> 36!
    r_diff = cache.get("Tính tổng 12 và 36", embedding=v1)
    assert r_diff.hit is False
    assert r_diff.rejected_number_mismatch is True
    assert cache.number_mismatch_rejections == 1

    # Without number guard, cosine=1.0 would cause a false hit!
    unsafe_cache = SemanticCache(threshold=0.95, require_same_numbers=False)
    unsafe_cache.put("Tính tổng 12 và 35", "Đáp án: 47", tier="local", embedding=v1)
    r_unsafe = unsafe_cache.get("Tính tổng 12 và 36", embedding=v1)
    assert r_unsafe.hit is True
    assert r_unsafe.match_type == "semantic"
