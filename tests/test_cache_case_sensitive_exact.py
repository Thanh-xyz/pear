"""AP306: exact keys preserve case; no claim about semantic safety."""
import pytest

from src.cache import SemanticCache, normalize_math_text


@pytest.mark.parametrize("symbol", ["A", "P", "X", "Δ"])
def test_case_distinct_questions_neither_hit_nor_overwrite_without_embeddings(symbol):
    cache = SemanticCache()
    upper_question = f"Cho {symbol} = 7, tính {symbol} + 2"
    lower_question = f"Cho {symbol.lower()} = 7, tính {symbol.lower()} + 2"
    # The public legacy normalization is intentionally unchanged.
    assert normalize_math_text(upper_question) == normalize_math_text(lower_question)
    upper = cache.put(upper_question, "upper payload", "local", metadata={"case": "upper"})
    miss = cache.get(lower_question)
    assert not miss.hit
    assert miss.match_type is None
    assert miss.entry is None
    lower = cache.put(lower_question, "lower payload", "pro", metadata={"case": "lower"})
    assert len(cache) == 2
    assert cache.get(upper_question).entry is upper
    assert cache.get(lower_question).entry is lower
    assert upper.answer == "upper payload"
    assert upper.metadata == {"case": "upper"}
    assert lower.answer == "lower payload"
    assert lower.metadata == {"case": "lower"}
    assert upper.embedding is lower.embedding is None


def test_whitespace_upsert_only_replaces_matching_case_and_semantic_row():
    cache = SemanticCache()
    old = cache.put("A = 7", "old upper", "local", embedding=[1, 0, 0])
    lower = cache.put("a = 7", "lower", "flash", embedding=[0, 1, 0])
    current = cache.put(" \tA  =\n7 ", "new upper", "pro", embedding=[0, 0, 1])
    assert len(cache) == 2
    for question, entry in [("A = 7", current), ("a = 7", lower)]:
        result = cache.get(question)
        assert result.match_type == "exact"
        assert result.entry is entry
    assert not cache.get("probe 7", embedding=[1, 0, 0]).hit
    assert cache.get("probe 7", embedding=[0, 0, 1]).entry is current
    assert cache.get("probe 7", embedding=[0, 1, 0]).entry is lower
    assert len(cache._exact_index) == len(cache._matrix_entries) == 2
    assert cache._matrix.shape == (2, 3)
    assert all(entry is not old for entry in cache._matrix_entries)


def test_exact_only_upsert_keeps_case_distinct_payloads():
    cache = SemanticCache()
    cache.put("P = 7", "old", "local")
    lower = cache.put("p = 7", "lower", "flash")
    current = cache.put("  P\t=   7\n", "new", "pro")
    assert len(cache) == 2
    assert cache.get("P = 7").entry is current
    assert cache.get("p = 7").entry is lower
    assert cache._matrix is None
    assert not cache._matrix_entries


def test_latex_command_case_is_not_folded_for_exact_lookup():
    cache = SemanticCache()
    entry = cache.put(r"Tính \Gamma(7)", "upper command", "local")
    assert not cache.get(r"Tính \gamma(7)").hit
    assert cache.get(r"Tính \Gamma(7)").entry is entry
