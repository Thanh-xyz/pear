"""AP467: real float32 cosine roundoff, without patched similarity values."""
import math

import numpy as np
import pytest

from src.cache import SemanticCache, _l2_normalize


VECTOR = np.ones(9, dtype=np.float64)


def assert_cosine(result, expected):
    assert type(result.similarity) is float
    assert math.isfinite(result.similarity)
    assert -1.0 <= result.similarity <= 1.0
    assert result.similarity == expected


def test_deterministic_float32_roundoff_witness():
    unit = _l2_normalize(VECTOR)
    assert unit.dtype == np.float32
    raw = float((unit[None, :] @ unit)[0])
    assert raw > 1.0
    assert raw - 1.0 <= 2 * np.finfo(np.float32).eps
    assert float((unit[None, :] @ -unit)[0]) < -1.0


@pytest.mark.parametrize("threshold", [0.0, 0.95, 1.0])
@pytest.mark.parametrize("encoded", [False, True])
def test_parallel_hit_antiparallel_miss_and_exact_hit(threshold, encoded):
    cache = SemanticCache(threshold=threshold,
                          encoder=(lambda _: VECTOR) if encoded else None)
    kwargs = {} if encoded else {"embedding": VECTOR}
    entry = cache.put("stored 7", "answer", "local", **kwargs)
    hit = cache.get("parallel 7", **kwargs)
    assert hit.hit and hit.match_type == "semantic" and hit.entry is entry
    assert_cosine(hit, 1.0)
    miss = cache.get("opposite 7", embedding=-VECTOR)
    assert not miss.hit and miss.entry is None
    assert not miss.rejected_number_mismatch
    assert_cosine(miss, -1.0)
    # Exact lookup must still bypass even an invalid explicit vector.
    exact = cache.get(" stored   7 ", embedding=[float("nan")])
    assert exact.hit and exact.match_type == "exact" and exact.entry is entry
    assert_cosine(exact, 1.0)
    assert (cache.hits, cache.misses) == (2, 1)


@pytest.mark.parametrize("guard", [True, False])
def test_roundoff_does_not_bypass_number_guard(guard):
    cache = SemanticCache(threshold=1, require_same_numbers=guard)
    entry = cache.put("stored 7", "answer", "local", embedding=VECTOR)
    result = cache.get("changed 8", embedding=VECTOR)
    assert result.hit is (not guard)
    assert result.rejected_number_mismatch is guard
    assert result.entry is (None if guard else entry)
    assert cache.number_mismatch_rejections == int(guard)
    assert_cosine(result, 1.0)


def test_multiple_entries_keep_raw_ranking_guard_fallback_and_upsert():
    cache = SemanticCache(threshold=1)
    cache.put("allowed 7", "old", "local", embedding=VECTOR)
    replacement = cache.put("allowed 7", "new", "pro", embedding=VECTOR)
    cache.put("blocked 8", "wrong numbers", "flash", embedding=VECTOR)
    assert len(cache) == 2
    raw = cache._matrix @ _l2_normalize(VECTOR)
    assert np.all(raw > 1.0)
    # Existing reverse-argsort tie order ranks the mismatching row first.
    assert np.argsort(raw)[::-1].tolist() == [1, 0]
    result = cache.get("query 7", embedding=VECTOR)
    assert result.hit and result.entry is replacement
    assert result.entry.answer == "new" and result.entry.tier == "pro"
    assert_cosine(result, 1.0)
    assert cache.number_mismatch_rejections == 0
    rejected = cache.get("query 9", embedding=VECTOR)
    assert not rejected.hit and rejected.rejected_number_mismatch
    assert_cosine(rejected, 1.0)


def test_in_domain_scores_selection_and_threshold_remain_unchanged():
    vector = np.ones(7)
    near = vector.copy()
    near[0] += 0.0003
    cache = SemanticCache(threshold=1)
    cache.put("near 7", "near", "local", embedding=near)
    cache.put("parallel 7", "parallel", "flash", embedding=vector)
    raw = cache._matrix @ _l2_normalize(vector)
    idx = int(np.argsort(raw)[::-1][0])
    result = cache.get("query 7", embedding=vector)
    assert result.hit is bool(float(raw[idx]) >= cache.threshold - 1e-12)
    assert result.entry is cache._matrix_entries[idx]
    assert_cosine(result, float(raw[idx]))
    # Clipping must not promote an ordinary below-threshold score into a hit.
    below = SemanticCache(threshold=1)
    below.put("stored 7", "answer", "local", embedding=[1, 0])
    miss = below.get("query 7", embedding=[1, 0.01])
    assert not miss.hit and not miss.rejected_number_mismatch
    assert 0 < miss.similarity < 1
