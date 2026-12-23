"""Offline atomicity and deterministic concurrency regressions (AP039)."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import numpy as np
import pytest

from src.cache import SemanticCache


def assert_consistent(cache):
    with cache._lock:
        assert all(e in cache._entries for e in cache._exact_index.values())
        if cache._matrix is None:
            assert not cache._matrix_entries
        else:
            assert len(cache._matrix_entries) == cache._matrix.shape[0]
            for row, entry in zip(cache._matrix, cache._matrix_entries):
                np.testing.assert_array_equal(row, entry.embedding)
                assert any(entry is e for e in cache._entries)


@pytest.mark.parametrize("embedding", [
    [1, 0, 0], [], [np.nan, 0], [np.inf, 0], [-np.inf, 0],
    [[1, 0]], 1.0, ["invalid", 0],
])
@pytest.mark.parametrize("existing", [False, True])
def test_failed_put_is_atomic(embedding, existing):
    cache = SemanticCache()
    cache.put("sum 12 35", "original", "local", embedding=[1, 0])
    before = (cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries)
    with pytest.raises((ValueError, TypeError)):
        cache.put("sum 12 35" if existing else "new 12 35", "bad", "pro",
                  embedding=embedding)
    assert all(a is b for a, b in zip(before, (
        cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries)))
    assert (len(cache), cache.hits, cache.misses, cache.hit_rate) == (1, 0, 0, None)
    assert cache.get("sum 12 35").entry.answer == "original"
    assert cache.get("paraphrase 12 35", embedding=[1, 0]).entry.answer == "original"
    assert_consistent(cache)


def test_allocation_failure_and_encoder_failure_leave_state_intact(monkeypatch):
    cache = SemanticCache()
    cache.put("seed", "original", "local", embedding=[1, 0])

    def fail(*args, **kwargs):
        raise RuntimeError("injected failure")

    with monkeypatch.context() as m:
        m.setattr(np, "vstack", fail)
        with pytest.raises(RuntimeError, match="injected"):
            cache.put("seed", "bad", "pro", embedding=[0, 1])
    cache.encoder = fail
    with pytest.raises(RuntimeError, match="injected"):
        cache.put("other", "bad", "pro")
    assert len(cache) == 1
    assert cache.get("seed").entry.answer == "original"
    assert cache.get("paraphrase", embedding=[1, 0]).entry.answer == "original"
    assert (cache.hits, cache.misses, cache.hit_rate) == (2, 0, 1.0)
    assert_consistent(cache)


def test_snapshot_survives_concurrent_put_and_encoder_has_no_lock():
    cache = SemanticCache(threshold=0.5)
    cache.put("old 7", "old", "local", embedding=[0.8, 0.6])
    entered, release = Event(), Event()

    def encode(_):
        entered.set()
        assert release.wait(5)
        return [1, 0]

    cache.encoder = encode
    with ThreadPoolExecutor(max_workers=2) as pool:
        reader = pool.submit(cache.get, "query 7")
        try:
            assert entered.wait(5)
            # This must complete while the reader's encoder is blocked.
            writer = pool.submit(cache.put, "new 7", "new", "pro", embedding=[1, 0])
            writer.result(timeout=5)
        finally:
            release.set()
        assert reader.result(timeout=5).entry.answer == "old"
    assert cache.get("query 7", embedding=[1, 0]).entry.answer == "new"
    assert_consistent(cache)


def test_parallel_first_puts_revalidate_dimension_and_allow_encoder_reentry():
    barrier = Barrier(2, timeout=5)
    cache = SemanticCache()

    def encode(question):
        assert not cache.get("").hit
        barrier.wait()
        return [1, 0] if question == "a" else [1, 0, 0]

    cache.encoder = encode
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(cache.put, q, q, "local") for q in ("a", "b")]
        outcomes = []
        for future in futures:
            try:
                outcomes.append(future.result(timeout=5))
            except ValueError:
                outcomes.append(None)
    assert sum(x is not None for x in outcomes) == 1
    assert (len(cache), cache.hits, cache.misses, cache.hit_rate) == (1, 0, 2, 0.0)
    assert_consistent(cache)


def test_concurrent_mixed_lookups_puts_and_counters():
    workers, rounds = 6, 30
    barrier = Barrier(workers, timeout=5)
    cache = SemanticCache()
    cache.put("seed 1", "answer 1", "local", embedding=[1, 0])

    def run(worker):
        barrier.wait()
        for i in range(rounds):
            cache.put(f"worker {worker} item {i}", "other", "flash", embedding=[0, 1])
            assert cache.get("seed 1").entry.answer == "answer 1"
            assert cache.get("paraphrase 1", embedding=[1, 0]).entry.answer == "answer 1"
            assert cache.get("different 2", embedding=[1, 0]).rejected_number_mismatch
            assert not cache.get("").hit
            assert 0 <= cache.hit_rate <= 1

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(run, worker) for worker in range(workers)]
        for future in futures:
            future.result(timeout=15)
    assert len(cache) == 1 + workers * rounds
    assert cache.hits == cache.misses == 2 * workers * rounds
    assert cache.number_mismatch_rejections == workers * rounds
    assert cache.hit_rate == 0.5
    assert_consistent(cache)


def test_embedding_is_owned_finite_and_zero_vector_is_rejected():
    cache = SemanticCache()
    source = np.array([1.0, 0.0])
    entry = cache.put("seed", "answer", "local", embedding=source)
    source[:] = 0
    np.testing.assert_array_equal(entry.embedding, [1, 0])
    assert not entry.embedding.flags.writeable
    huge = cache.put("huge", "answer", "local", embedding=[1e300, 1e300])
    assert np.linalg.norm(huge.embedding) == pytest.approx(1)
    with pytest.raises(ValueError, match="non-zero norm"):
        cache.put("zero", "zero", "local", embedding=[0, 0])
    assert len(cache) == 2
    assert_consistent(cache)
