"""AP200: synthetic caller-mutation regressions, not a thread-safety proof."""
from dataclasses import FrozenInstanceError

import numpy as np
import pytest

from src.cache import SemanticCache


def published(cache, source):
    entry = cache.put("Sum 7", "old", "local", embedding=[1, 0],
                      metadata={"nested": {"items": ["original"]}})
    if source == "put":
        return entry
    query = "Sum 7" if source == "exact" else "paraphrase 7"
    result = cache.get(query, embedding=[1, 0])
    assert result.match_type == source
    return result.entry


@pytest.mark.parametrize("source", ["put", "exact", "semantic"])
@pytest.mark.parametrize("field,value", [
    ("answer", "corrupt"), ("tier", "pro"), ("question", "other 8"),
    ("normalized", "other 8"), ("numbers", ("8",)),
    ("embedding", np.array([0, 1])), ("metadata", {"corrupt": True}),
])
def test_published_fields_reject_assignment(source, field, value):
    cache = SemanticCache()
    entry = published(cache, source)
    with pytest.raises(FrozenInstanceError):
        setattr(entry, field, value)
    for query in ("sum 7", "paraphrase 7"):
        result = cache.get(query, embedding=[1, 0])
        assert (result.entry.question, result.entry.normalized,
                result.entry.numbers, result.entry.answer, result.entry.tier) == (
                    "Sum 7", "sum 7", ("7",), "old", "local")
    assert not cache.get("paraphrase 8", embedding=[1, 0]).hit


@pytest.mark.parametrize("source", ["put", "exact", "semantic"])
def test_nested_metadata_reads_are_detached(source):
    cache = SemanticCache()
    entry = published(cache, source)
    metadata = entry.metadata
    metadata["nested"]["items"].append("corrupt")
    metadata["new"] = True
    entry.metadata["nested"]["items"].clear()
    for query in ("sum 7", "paraphrase 7"):
        assert cache.get(query, embedding=[1, 0]).entry.metadata == {
            "nested": {"items": ["original"]}}


def test_metadata_input_and_exact_only_entries_are_isolated():
    cache = SemanticCache()
    metadata = {"nested": {"items": ["original"]}}
    entry = cache.put("seed", "answer", "local", metadata=metadata)
    metadata["nested"]["items"][0] = "corrupt"
    metadata.clear()
    assert entry.embedding is None
    assert cache.get("seed").entry.metadata == {"nested": {"items": ["original"]}}
    assert (cache.hits, cache.misses, cache.hit_rate) == (1, 0, 1.0)


@pytest.mark.parametrize("source", ["put", "exact", "semantic"])
def test_embedding_cannot_be_written_or_made_writeable(source):
    cache = SemanticCache()
    entry = published(cache, source)
    with pytest.raises(ValueError):
        entry.embedding[:] = [0, 1]
    array = entry.embedding
    while isinstance(array, np.ndarray):
        with pytest.raises(ValueError):
            array.setflags(write=True)
        array = array.base
    assert isinstance(array, bytes)
    assert cache.get("paraphrase 7", embedding=[1, 0]).entry.answer == "old"
    assert not cache.get("paraphrase 7", embedding=[0, 1]).hit


def test_input_embedding_and_old_snapshots_survive_upsert():
    cache = SemanticCache(threshold=0.75)
    vector = np.array([1.0, 0.0])
    metadata = {"nested": ["old"]}
    old = cache.put("seed 7", "old", "local", embedding=vector, metadata=metadata)
    old_exact = cache.get("seed 7").entry
    old_semantic = cache.get("paraphrase 7", embedding=[1, 0]).entry
    vector[:] = [0, 1]
    metadata["nested"].append("corrupt")
    assert cache.get("paraphrase 7", embedding=[1, 0]).entry.answer == "old"
    cache.put(" seed   7 ", "new", "pro", embedding=[0.8, 0.6],
              metadata={"nested": ["new"]})
    for snapshot in (old, old_exact, old_semantic):
        assert (snapshot.answer, snapshot.tier, snapshot.metadata) == (
            "old", "local", {"nested": ["old"]})
        np.testing.assert_array_equal(snapshot.embedding, [1, 0])
    for query in ("seed 7", "paraphrase 7"):
        current = cache.get(query, embedding=[1, 0]).entry
        assert (current.answer, current.tier, current.metadata) == (
            "new", "pro", {"nested": ["new"]})
    assert len(cache) == 1
