"""AP367: public put payload contract; synthetic vectors, no live inference."""
from unittest.mock import Mock

import numpy as np
import pytest

from src.cache import SemanticCache


INVALID_PAYLOADS = [
    pytest.param("answer", value, id=f"answer-{name}")
    for name, value in [
        ("none", None), ("int", 7), ("bool", False), ("bytes", b"answer"),
        ("list", ["answer"]), ("dict", {"answer": "text"}),
        ("empty", ""), ("spaces", "   "), ("tabs-lines", "\t\r\n"),
        ("unicode-space", "\u2003\u00a0"),
    ]
] + [
    pytest.param("tier", value, id=f"tier-{name}")
    for name, value in [
        ("none", None), ("int", 1), ("bool", True), ("bytes", b"local"),
        ("list", ["local"]), ("dict", {"local": True}),
        ("array", np.array(["local", "pro"])),
        ("empty", ""), ("spaces", "  "), ("unknown", "remote"),
        ("uppercase", "LOCAL"), ("padded", " local "),
    ]
]


@pytest.mark.parametrize("field,value", INVALID_PAYLOADS)
@pytest.mark.parametrize("supplied_embedding", [False, True])
@pytest.mark.parametrize("operation", ["empty", "insert", "replace"])
def test_invalid_payload_never_encodes_or_changes_snapshot(
    field, value, supplied_embedding, operation
):
    encoder = Mock(side_effect=AssertionError("invalid payload reached encoder"))
    cache = SemanticCache(encoder=encoder)
    old = other = None
    if operation != "empty":
        old = cache.put("Sum 7", "old answer", "flash", embedding=[1, 0],
                        metadata={"revision": ["old"]})
        other = cache.put("Other 7", "other answer", "local", embedding=[0, 1])
    before = (cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries)
    counters = (cache.hits, cache.misses, cache.number_mismatch_rejections)
    question = "  Sum   7 " if operation == "replace" else "New 7"
    payload = {"answer": "new answer", "tier": "pro"}
    payload[field] = value
    kwargs = {"embedding": [0, 1]} if supplied_embedding else {}
    with pytest.raises(ValueError, match=field):
        cache.put(question, **payload, metadata={"revision": ["new"]}, **kwargs)
    encoder.assert_not_called()
    assert all(a is b for a, b in zip(before, (
        cache._entries, cache._exact_index, cache._matrix, cache._matrix_entries)))
    assert (cache.hits, cache.misses, cache.number_mismatch_rejections) == counters
    assert len(cache) == (0 if operation == "empty" else 2)
    if old is None:
        assert not cache.get(question, embedding=[1, 0]).hit
        assert not cache.get("Synthetic query 7", embedding=[1, 0]).hit
    else:
        exact = cache.get(" Sum  7 ")
        semantic = cache.get("Synthetic query 7", embedding=[1, 0])
        assert exact.hit and exact.match_type == "exact" and exact.entry is old
        assert semantic.hit and semantic.match_type == "semantic" and semantic.entry is old
        assert (old.answer, old.tier, old.metadata) == (
            "old answer", "flash", {"revision": ["old"]})
        np.testing.assert_array_equal(old.embedding, [1, 0])
        assert cache.get("Other 7").entry is other
        assert cache.get("Other query 7", embedding=[0, 1]).entry is other
        if operation == "insert":
            assert not cache.get(question, embedding=[-1, 0]).hit
    encoder.assert_not_called()


@pytest.mark.parametrize("tier", ["local", "flash", "pro"])
@pytest.mark.parametrize("encoded", [False, True])
def test_valid_answer_preserved_verbatim_on_insert_and_replacement(tier, encoded):
    encoder = Mock(return_value=[1, 0]) if encoded else None
    cache = SemanticCache(encoder=encoder)
    answer = " \tĐáp án: $\\frac{7}{2}$\n\\boxed{3.5}\n  "
    kwargs = {} if encoded else {"embedding": [1, 0]}
    for question in ("Sum 7", "  Sum   7 "):
        entry = cache.put(question, answer, tier, **kwargs)
        assert entry.answer == answer and entry.tier == tier
        assert len(cache) == 1
        exact = cache.get("Sum 7")
        semantic = cache.get("Synthetic query 7", embedding=[1, 0])
        assert exact.match_type == "exact" and exact.entry is entry
        assert semantic.match_type == "semantic" and semantic.entry is entry
        assert exact.entry.answer == semantic.entry.answer == answer
    if encoder is not None:
        assert encoder.call_count == 2


@pytest.mark.parametrize("tier", ["local", "flash", "pro"])
def test_valid_exact_only_payload(tier):
    cache = SemanticCache()
    answer = " \n\\boxed{7}\t "
    entry = cache.put("Sum 7", answer, tier)
    assert entry.embedding is None
    assert cache.get("Sum 7").entry is entry
    assert entry.answer == answer and entry.tier == tier
    assert not cache.get("Synthetic query 7", embedding=[1, 0]).hit
