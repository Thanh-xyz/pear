"""AP422: real-domain cosine validation, synthetic/offline only."""
import warnings
from unittest.mock import Mock

import numpy as np
import pytest

from src.cache import SemanticCache


@pytest.fixture(autouse=True)
def no_lossy_cast_warning():
    # A cast-then-check implementation must fail, not merely emit ComplexWarning.
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        yield


@pytest.fixture(params=[np.complex64, np.complex128])
def complex_vector(request):
    return request.param


@pytest.mark.parametrize("imaginary", [0, 2])
@pytest.mark.parametrize("encoded", [False, True])
@pytest.mark.parametrize("operation", ["empty", "insert", "replace"])
def test_complex_put_preserves_snapshot(complex_vector, imaginary, encoded, operation):
    vector = np.array([1 + imaginary * 1j, 0], dtype=complex_vector)
    original = vector.copy()
    encoder = Mock(return_value=vector)
    cache = SemanticCache(encoder=encoder)
    old = other = None
    if operation != "empty":
        old = cache.put("seed 7", "old", "local", embedding=[1, 0],
                        metadata={"revision": ["old"]})
        other = cache.put("other 7", "other", "flash", embedding=[0, 1])
        assert cache.get("seed 7").entry is old
        assert cache.get("probe 7", embedding=[1, 0]).entry is old
    before = (cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries)
    counters = cache.hits, cache.misses, cache.number_mismatch_rejections
    question = " seed   7 " if operation == "replace" else "new 7"
    with pytest.raises(ValueError, match="real-valued.*complex"):
        cache.put(question, "new", "pro", metadata={"revision": ["new"]},
                  **({} if encoded else {"embedding": vector}))
    assert all(a is b for a, b in zip(before, (
        cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries)))
    assert (cache.hits, cache.misses, cache.number_mismatch_rejections) == counters
    assert len(cache) == (0 if operation == "empty" else 2)
    assert encoder.call_count == int(encoded)
    np.testing.assert_array_equal(vector, original)
    if old is not None:
        assert cache.get("seed 7").entry is old
        assert cache.get("probe 7", embedding=[1, 0]).entry is old
        assert cache.get("other 7").entry is other
        assert cache.get("another probe 7", embedding=[0, 1]).entry is other
        assert (old.answer, old.tier, old.metadata) == (
            "old", "local", {"revision": ["old"]})
    if operation != "replace":
        assert not cache.get("new 7", embedding=[-1, 0]).hit


@pytest.mark.parametrize("imaginary", [0, 2])
@pytest.mark.parametrize("encoded", [False, True])
def test_complex_semantic_query_rejected(complex_vector, imaginary, encoded):
    vector = np.array([1 + imaginary * 1j, 0], dtype=complex_vector)
    encoder = Mock(return_value=vector)
    cache = SemanticCache(threshold=0, encoder=encoder)
    entry = cache.put("seed 7", "old", "local", embedding=[1, 0])
    with pytest.raises(ValueError, match="real-valued.*complex"):
        cache.get("probe 7", **({} if encoded else {"embedding": vector}))
    assert cache.hits == cache.misses == cache.number_mismatch_rejections == 0
    assert encoder.call_count == int(encoded)
    assert cache.get("seed 7").entry is entry
    assert cache.get("probe 7", embedding=[1, 0]).entry is entry


@pytest.mark.parametrize("imaginary", [0, 2])
@pytest.mark.parametrize("exact_only", [False, True])
def test_explicit_complex_query_without_semantic_rows(complex_vector, imaginary, exact_only):
    cache = SemanticCache()
    if exact_only:
        cache.put("seed 7", "old", "local")
    vector = np.array([1 + imaginary * 1j, 0], dtype=complex_vector)
    with pytest.raises(ValueError, match="real-valued.*complex"):
        cache.get("probe 7", embedding=vector)
    assert cache.hits == cache.misses == 0


@pytest.mark.parametrize("imaginary", [0, 2])
@pytest.mark.parametrize("supplied", [False, True])
def test_exact_hit_still_bypasses_complex_embedding_and_encoder(
    complex_vector, imaginary, supplied
):
    vector = np.array([1 + imaginary * 1j, 0], dtype=complex_vector)
    cache = SemanticCache()
    entry = cache.put("seed 7", "old", "local")
    cache.encoder = Mock(side_effect=AssertionError("exact hit must not encode"))
    result = cache.get(" seed   7 ", **({"embedding": vector} if supplied else {}))
    assert result.hit and result.match_type == "exact" and result.entry is entry
    assert result.similarity == 1
    cache.encoder.assert_not_called()


@pytest.mark.parametrize("stored_dtype", [np.float32, np.float64, np.int64])
@pytest.mark.parametrize("query_dtype", [np.float32, np.float64, np.int64])
@pytest.mark.parametrize("encoded", [False, True])
def test_real_vectors_preserve_cosine_and_lookup(stored_dtype, query_dtype, encoded):
    stored = np.array([3, 4], dtype=stored_dtype)
    query = np.array([4, 3], dtype=query_dtype)
    encoder = Mock(side_effect=[stored, query])
    cache = SemanticCache(threshold=0.95, encoder=encoder if encoded else None)
    entry = cache.put("seed 7", "old", "local",
                      **({} if encoded else {"embedding": stored}))
    result = cache.get("probe 7", **({} if encoded else {"embedding": query}))
    assert result.hit and result.match_type == "semantic" and result.entry is entry
    assert result.similarity == pytest.approx(24 / 25, abs=2e-7)
    np.testing.assert_allclose(entry.embedding, [0.6, 0.8], atol=1e-7)
    np.testing.assert_array_equal(stored, [3, 4])
    np.testing.assert_array_equal(query, [4, 3])
    assert encoder.call_count == (2 if encoded else 0)
