"""AP400: offline cosine direction contract, not semantic-quality evidence."""
from unittest.mock import Mock

import numpy as np
import pytest

from src.cache import SemanticCache


@pytest.mark.parametrize("encoded", [False, True])
@pytest.mark.parametrize("operation", ["empty", "insert", "replace"])
@pytest.mark.parametrize("zero", [[0.0, 0.0], [-0.0, 0.0]])
def test_zero_put_is_atomic(encoded, operation, zero):
    encoder = Mock(return_value=zero)
    cache = SemanticCache(threshold=0, encoder=encoder)
    old = None
    if operation != "empty":
        old = cache.put("seed 7", "old", "local", embedding=[1, 0],
                        metadata={"revision": ["old"]})
    before = (cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries)
    question = " seed   7 " if operation == "replace" else "new 7"
    with pytest.raises(ValueError, match="non-zero norm.*cosine"):
        cache.put(question, "new", "pro", **({} if encoded else {"embedding": zero}))
    assert all(a is b for a, b in zip(before, (
        cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries)))
    assert (cache.hits, cache.misses, cache.number_mismatch_rejections) == (0, 0, 0)
    assert len(cache) == (0 if operation == "empty" else 1)
    assert encoder.call_count == int(encoded)
    if old is not None:
        assert cache.get("seed 7").entry is old
        assert cache.get("probe 7", embedding=[1, 0]).entry is old
        assert (old.answer, old.tier, old.metadata) == ("old", "local", {"revision": ["old"]})


@pytest.mark.parametrize("encoded", [False, True])
def test_zero_query_cannot_hit_at_threshold_zero(encoded):
    encoder = Mock(return_value=[0, -0.0])
    cache = SemanticCache(threshold=0, encoder=encoder)
    entry = cache.put("seed 7", "old", "local", embedding=[1, 0])
    with pytest.raises(ValueError, match="non-zero norm.*cosine"):
        cache.get("probe 7", **({} if encoded else {"embedding": [0, 0]}))
    assert cache.hits == cache.misses == 0
    assert cache.get("seed 7").entry is entry
    assert encoder.call_count == int(encoded)


@pytest.mark.parametrize("exact_only", [False, True])
def test_explicit_zero_query_rejected_without_semantic_rows(exact_only):
    cache = SemanticCache(threshold=0)
    if exact_only:
        cache.put("seed 7", "old", "local")
    with pytest.raises(ValueError, match="non-zero norm"):
        cache.get("probe 7", embedding=[0, 0])
    assert cache.hits == cache.misses == 0


@pytest.mark.parametrize("supplied", [False, True])
def test_exact_hit_needs_no_direction_or_encoder(supplied):
    cache = SemanticCache()
    entry = cache.put("seed 7", "old", "local")
    cache.encoder = Mock(side_effect=AssertionError("exact hit called encoder"))
    result = cache.get(" seed   7 ", **({"embedding": [0, 0]} if supplied else {}))
    assert result.hit and result.match_type == "exact" and result.entry is entry
    cache.encoder.assert_not_called()


EXTREMES = [1e-300, 1e300, np.nextafter(0.0, 1.0), np.finfo(np.float64).max]


@pytest.mark.parametrize("stored_scale", EXTREMES)
@pytest.mark.parametrize("query_scale", EXTREMES)
def test_nonzero_extreme_vectors_preserve_direction(stored_scale, query_scale):
    # Both the smallest subnormal and largest finite float must keep direction.
    # Squaring the former underflows; squaring the latter overflows.
    stored = np.array([stored_scale, -stored_scale])
    query = np.array([query_scale, -query_scale])
    originals = stored.copy(), query.copy()
    cache = SemanticCache(threshold=0.95)
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        entry = cache.put("seed 7", "old", "local", embedding=stored)
        result = cache.get("probe 7", embedding=query)
    assert np.all(np.isfinite(entry.embedding))
    np.testing.assert_allclose(entry.embedding, [2**-0.5, -2**-0.5], atol=1e-7)
    assert result.hit and result.match_type == "semantic" and result.entry is entry
    assert result.similarity == pytest.approx(1, abs=2e-7)
    np.testing.assert_array_equal(stored, originals[0])
    np.testing.assert_array_equal(query, originals[1])
