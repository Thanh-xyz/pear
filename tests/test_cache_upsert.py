"""Synthetic normalized-question replacement regressions (AP173)."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import numpy as np
import pytest

from src.cache import SemanticCache


def test_upsert_exact_and_semantic_use_current_payload_without_ties():
    cache = SemanticCache(threshold=0.75)
    old = cache.put("Sum 7", "stale", "local", embedding=[1, 0],
                    metadata={"revision": "old", "removed": True})
    current = cache.put("  Sum   7 ", "current", "pro", embedding=[0.8, 0.6],
                        metadata={"revision": "new"})
    assert cache.get("Sum 7").entry is current
    # Old cosine=1, new cosine=0.8: old implementation deterministically
    # selects stale, regardless of argsort tie behavior.
    result = cache.get("paraphrase 7", embedding=[1, 0])
    assert result.match_type == "semantic"
    assert result.entry is current
    assert (result.entry.answer, result.entry.tier, result.entry.metadata) == (
        "current", "pro", {"revision": "new"})
    assert len(cache) == 1
    assert old.answer == "stale"  # Retained snapshots are not mutated.


def test_changed_embedding_removes_old_neighborhood_and_preserves_other_rows():
    cache = SemanticCache()
    cache.put("seed 7", "old", "local", embedding=[1, 0, 0])
    other = cache.put("other 7", "other", "flash", embedding=[0, 0, 1])
    current = cache.put(" seed   7 ", "new", "pro", embedding=[0, 1, 0])
    assert not cache.get("paraphrase 7", embedding=[1, 0, 0]).hit
    assert cache.get("paraphrase 7", embedding=[0, 1, 0]).entry is current
    assert cache.get("paraphrase 7", embedding=[0, 0, 1]).entry is other
    assert len(cache) == 2


@pytest.mark.parametrize("with_other", [False, True])
def test_embedding_can_be_removed_and_added_again(with_other):
    cache = SemanticCache()
    cache.put("seed 7", "old", "local", embedding=[1, 0])
    if with_other:
        cache.put("other 7", "other", "local", embedding=[0, 1])
    current = cache.put(" seed   7 ", "exact only", "pro")
    assert current.embedding is None
    assert cache.get("seed 7").entry is current
    assert not cache.get("paraphrase 7", embedding=[1, 0]).hit
    current = cache.put("seed 7", "embedded again", "flash", embedding=[1, 0])
    assert cache.get("paraphrase 7", embedding=[1, 0]).entry is current
    assert len(cache) == 1 + with_other


@pytest.mark.parametrize("failure", ["encoder", "dimension"])
def test_failed_replacement_preserves_published_state(failure):
    cache = SemanticCache()
    old = cache.put("seed 7", "old", "local", embedding=[1, 0],
                    metadata={"revision": "old"})
    before = (cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries)

    def fail(_):
        raise RuntimeError("encoder failed")

    if failure == "encoder":
        cache.encoder = fail
        kwargs, error = {}, RuntimeError
    else:
        kwargs, error = {"embedding": [1, 0, 0]}, ValueError
    with pytest.raises(error):
        cache.put(" seed   7 ", "bad", "pro", metadata={"revision": "bad"}, **kwargs)
    assert all(a is b for a, b in zip(before, (
        cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries)))
    assert cache.get("seed 7").entry is old
    assert cache.get("paraphrase 7", embedding=[1, 0]).entry is old
    assert len(cache) == 1


def test_encoder_replacement_and_default_metadata():
    cache = SemanticCache(encoder=lambda _: np.array([1, 0]))
    cache.put("seed", "old", "local", metadata={"old": True})
    current = cache.put(" seed ", "new", "flash")
    assert cache.get("paraphrase").entry is current
    assert current.metadata == {}
    assert len(cache) == 1


def test_inflight_reader_keeps_old_snapshot_then_new_readers_use_replacement():
    cache = SemanticCache(threshold=0.75)
    old = cache.put("seed 7", "old", "local", embedding=[1, 0])
    entered, release = Event(), Event()

    def encode(_):
        entered.set()
        assert release.wait(5)
        return [1, 0]

    cache.encoder = encode
    with ThreadPoolExecutor(max_workers=1) as pool:
        reader = pool.submit(cache.get, "paraphrase 7")
        try:
            assert entered.wait(5)
            current = cache.put(" seed   7 ", "new", "pro", embedding=[0.8, 0.6])
        finally:
            release.set()
        assert reader.result(timeout=5).entry is old
    assert cache.get("paraphrase 7", embedding=[1, 0]).entry is current
    assert len(cache) == 1
