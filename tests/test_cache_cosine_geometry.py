"""AP185: synthetic cosine geometry, independently of model/text quality."""
from itertools import combinations, product
from math import fsum, sqrt

import numpy as np
import pytest

from src.cache import SemanticCache, extract_number_signature, normalize_math_text


QUESTIONS = ("Kho alpha có 7 vật", "Kho beta chứa 7 vật", "Kho gamma giữ 7 vật")
QUERY = "Hỏi kho nào với 7 vật"
VECTORS = ((3.0, 4.0, 0.0), (4.0, -3.0, 0.0), (-3.0, 0.0, 4.0))
SCALES = (0.25, 1.0, 4.0)
ATOL = 2e-7  # Cache stores float32; oracle uses Python scalar arithmetic.


def cosine(left, right):
    """Do not call cache normalization, numpy norm, or its matrix product."""
    dot = fsum(float(a) * float(b) for a, b in zip(left, right))
    left_norm = sqrt(fsum(float(a) ** 2 for a in left))
    right_norm = sqrt(fsum(float(b) ** 2 for b in right))
    return dot / (left_norm * right_norm)


@pytest.fixture
def semantic_texts():
    texts = (*QUESTIONS, QUERY)
    assert len({normalize_math_text(text) for text in texts}) == len(texts)
    assert {extract_number_signature(text) for text in texts} == {("7",)}
    return QUESTIONS, QUERY


@pytest.mark.parametrize("stored_scales", list(product(SCALES, repeat=3)))
@pytest.mark.parametrize("query_scale", SCALES)
@pytest.mark.parametrize("direction,threshold,winner,expected_hit", [
    pytest.param((4.0, 3.0, 0.0), 0.90, 0, True, id="original-hit"),
    pytest.param((4.0, 3.0, 0.0), 0.99, 0, False, id="above-cosine-miss"),
    pytest.param((3.0, -4.0, 0.0), 0.90, 1, True, id="rotation-changes-winner"),
    pytest.param((1.0, 1.0, 5.0), 0.90, 2, False, id="rotation-causes-miss"),
])
def test_positive_scaling_matches_independent_cosine(
    semantic_texts, stored_scales, query_scale, direction, threshold, winner, expected_hit
):
    questions, query_text = semantic_texts
    stored = [np.array(vector) * scale for vector, scale in zip(VECTORS, stored_scales)]
    query = np.array(direction) * query_scale
    before = [vector.copy() for vector in (*stored, query)]
    scores = [cosine(vector, query) for vector in stored]
    baseline = [cosine(vector, direction) for vector in VECTORS]
    assert scores == pytest.approx(baseline, abs=1e-14)
    # No ranking depends on argsort tie behavior, nor threshold tolerance.
    assert min(abs(a - b) for a, b in combinations(scores, 2)) > 0.02
    assert max(range(len(scores)), key=scores.__getitem__) == winner
    assert abs(scores[winner] - threshold) > 0.02
    assert (scores[winner] >= threshold) is expected_hit

    cache = SemanticCache(threshold=threshold)
    entries = [cache.put(question, f"synthetic-answer-{i}", tier, embedding=vector)
               for i, (question, tier, vector) in enumerate(
                   zip(questions, ("local", "flash", "pro"), stored))]
    result = cache.get(query_text, embedding=query)
    assert result.hit is expected_hit
    assert result.similarity == pytest.approx(scores[winner], abs=ATOL)
    assert not result.rejected_number_mismatch
    if expected_hit:
        assert result.match_type == "semantic"  # Never an exact-index shortcut.
        assert result.entry is entries[winner]
        assert result.entry.answer == f"synthetic-answer-{winner}"
        assert result.entry.tier == ("local", "flash", "pro")[winner]
    else:
        assert result.match_type is None
        assert result.entry is None
    for vector, original in zip((*stored, query), before):
        np.testing.assert_array_equal(vector, original)


@pytest.mark.parametrize("dtype", [np.float32, np.float64])
def test_caller_vector_ownership_survives_mutation(semantic_texts, dtype):
    questions, query_text = semantic_texts
    stored = [np.array(vector, dtype=dtype) for vector in VECTORS]
    before = [vector.copy() for vector in stored]
    cache = SemanticCache(threshold=0.9)
    entries = [cache.put(question, "synthetic", "local", embedding=vector)
               for question, vector in zip(questions, stored)]
    for vector, original, entry in zip(stored, before, entries):
        np.testing.assert_array_equal(vector, original)
        assert not np.shares_memory(vector, entry.embedding)
        vector[:] = (0, 0, -2)  # Caller mutation must not rotate cached rows.

    query = np.array([4, 3, 0], dtype=dtype)
    query_before = query.copy()
    first = cache.get(query_text, embedding=query)
    np.testing.assert_array_equal(query, query_before)
    query[:] = (0, 0, -2)
    second = cache.get(query_text, embedding=query_before)
    for result in (first, second):
        assert result.hit and result.match_type == "semantic"
        assert result.entry is entries[0]
        assert result.similarity == pytest.approx(cosine(VECTORS[0], query_before), abs=ATOL)
