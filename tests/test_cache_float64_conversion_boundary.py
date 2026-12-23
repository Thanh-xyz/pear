"""AP450: float64 conversion failures are atomic data errors, offline only."""
import warnings
from unittest.mock import Mock

import numpy as np
import pytest

from src.cache import SemanticCache


@pytest.fixture(autouse=True)
def no_runtime_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        yield


@pytest.fixture(params=["positive-int", "negative-int", "object-int", "longdouble"])
def invalid_vector(request):
    if request.param == "longdouble":
        if np.finfo(np.longdouble).max <= np.finfo(np.float64).max:
            pytest.skip("Platform longdouble has no finite range beyond float64")
        value = np.longdouble(np.finfo(np.float64).max) * np.longdouble(2)
        assert np.isfinite(value) and value > np.finfo(np.float64).max
        return np.array([value, -value], dtype=np.longdouble)
    huge = 10**1000
    if request.param == "object-int":
        return np.array([huge, 1], dtype=object)
    return [huge if request.param == "positive-int" else -huge, 1]


def snapshot(cache):
    return (
        (cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries),
        None if cache._matrix is None else cache._matrix.tobytes(),
        tuple(cache._entries), tuple(cache._exact_index.items()),
        (cache.hits, cache.misses, cache.number_mismatch_rejections),
    )


def assert_unchanged(cache, before):
    after = snapshot(cache)
    assert all(old is new for old, new in zip(before[0], after[0]))
    assert after[1:] == before[1:]


def seed(cache):
    old = cache.put("seed 7", "old", "local", embedding=[1, 0],
                    metadata={"revision": ["old"]})
    cache.put("other 7", "other", "flash", embedding=[0, 1])
    assert cache.get("seed 7").entry is old
    assert not cache.get("probe 8", embedding=[1, 0]).hit
    assert cache.number_mismatch_rejections == 1
    return old


@pytest.mark.parametrize("encoded", [False, True])
@pytest.mark.parametrize("operation", ["empty", "insert", "replace", "query"])
def test_conversion_failure_preserves_entire_snapshot(invalid_vector, encoded, operation):
    encoder = Mock(return_value=invalid_vector)
    cache = SemanticCache(encoder=encoder)
    old = None if operation == "empty" else seed(cache)
    before = snapshot(cache)
    original = (invalid_vector.copy() if isinstance(invalid_vector, np.ndarray)
                else list(invalid_vector))
    kwargs = {} if encoded else {"embedding": invalid_vector}
    # Exercise callers with a non-default floating-point policy as well.
    with np.errstate(over="warn", invalid="warn"):
        with pytest.raises(ValueError, match="Embedding.*conversion.*float64"):
            if operation == "query":
                cache.get("probe 7", **kwargs)
            else:
                question = " seed   7 " if operation == "replace" else "new 7"
                cache.put(question, "new", "pro", metadata={"revision": ["new"]},
                          **kwargs)
    assert_unchanged(cache, before)
    assert encoder.call_count == int(encoded)
    np.testing.assert_array_equal(invalid_vector, original)
    if old is not None:
        assert cache.get("seed 7").entry is old
        assert cache.get("probe 7", embedding=[1, 0]).entry is old
        assert (old.answer, old.tier, old.metadata) == (
            "old", "local", {"revision": ["old"]})


@pytest.mark.parametrize("exact_only", [False, True])
def test_explicit_invalid_query_without_semantic_rows(invalid_vector, exact_only):
    cache = SemanticCache()
    if exact_only:
        cache.put("seed 7", "old", "local")
    before = snapshot(cache)
    with pytest.raises(ValueError, match="Embedding.*conversion.*float64"):
        cache.get("probe 7", embedding=invalid_vector)
    assert_unchanged(cache, before)


@pytest.mark.parametrize("supplied", [False, True])
def test_exact_hit_bypasses_conversion_and_encoder(invalid_vector, supplied):
    cache = SemanticCache()
    old = cache.put("seed 7", "old", "local")
    cache.encoder = Mock(side_effect=AssertionError("exact hit must not encode"))
    result = cache.get(" seed   7 ",
                       **({"embedding": invalid_vector} if supplied else {}))
    assert result.hit and result.match_type == "exact" and result.entry is old
    cache.encoder.assert_not_called()


@pytest.mark.parametrize("encoded", [False, True])
def test_largest_finite_float64_still_normalizes_scale_first(encoded):
    largest = np.finfo(np.float64).max
    vector = np.array([largest, -largest])
    original = vector.copy()
    encoder = Mock(return_value=vector)
    cache = SemanticCache(encoder=encoder if encoded else None)
    kwargs = {} if encoded else {"embedding": vector}
    with np.errstate(all="raise"):
        entry = cache.put("seed 7", "old", "local", **kwargs)
        replacement = cache.put("seed 7", "new", "pro", **kwargs)
        result = cache.get("probe 7", **kwargs)
    assert entry is not replacement
    assert result.hit and result.match_type == "semantic" and result.entry is replacement
    assert result.similarity == pytest.approx(1, abs=2e-7)
    np.testing.assert_allclose(replacement.embedding, [2**-0.5, -2**-0.5], atol=1e-7)
    np.testing.assert_array_equal(vector, original)
    assert encoder.call_count == (3 if encoded else 0)
