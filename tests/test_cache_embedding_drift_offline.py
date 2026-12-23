"""Encoder-coordinate compatibility controls, not encoder-quality evaluation."""
import numpy as np
import pytest

from examples.cache_embedding_drift_offline import (
    ENTRIES, ORACLE, QUERIES, ROTATION, SCENARIOS, THETA, build_cache, encode, run_example,
)
from src.cache import extract_number_signature, normalize_math_text


def test_fixed_rotation_preserves_joint_cosines_without_ties():
    rotation = np.asarray(ROTATION)
    np.testing.assert_allclose(rotation.T @ rotation, np.eye(2), atol=1e-15)
    assert np.linalg.det(rotation) == pytest.approx(1.0)

    def similarities(rotated):
        entries = np.array([encode(text, rotated=rotated) for _, text, _ in ENTRIES])
        queries = np.array([encode(text, rotated=rotated) for _, text in QUERIES])
        entries /= np.linalg.norm(entries, axis=1, keepdims=True)
        queries /= np.linalg.norm(queries, axis=1, keepdims=True)
        return queries @ entries.T

    old, new = similarities(False), similarities(True)
    np.testing.assert_allclose(old, new, atol=1e-15)
    assert np.all(np.abs(old[:, 0] - old[:, 1]) > 0.8)
    assert np.all(np.max(old, axis=1) > THETA + 0.04)


def test_paraphrases_are_not_exact_and_numeric_guard_cannot_explain_drift():
    texts = {normalize_math_text(text) for _, text, _ in ENTRIES}
    for query_id, text in QUERIES:
        assert normalize_math_text(text) not in texts
        assert ORACLE[query_id] in {key for key, _, _ in ENTRIES}
    assert {extract_number_signature(text) for _, text in QUERIES} == {("1", "2")}
    assert {extract_number_signature(text) for _, text, _ in ENTRIES} == {("1", "2")}


def test_real_cache_controlled_encoder_drift_outcomes_and_denominators():
    report = run_example()
    expected = {"baseline": (2, 0, 0), "query_only_rotated": (0, 1, 1),
                "both_rotated": (2, 0, 0)}
    for row in report["rows"]:
        assert tuple(row[key] for key in ("correct_entry_hits", "wrong_entry_hits", "misses")) == expected[row["scenario"]]
        assert row["total_queries"] == sum(expected[row["scenario"]]) == 2
        assert row["dimension"] == row["cache_size"] == 2
        assert row["require_same_numbers"] is True
        assert row["theta"] == THETA
        assert row["correct_hit_precision_denominator"] == row["evaluated_hits"]
        assert row["correct_hit_precision"] == (0.0 if row["scenario"] == "query_only_rotated" else 1.0)
    observations = {(r["scenario"], r["query_id"]): r for r in report["observations"]}
    wrong = observations["query_only_rotated", "sum_paraphrase"]
    assert wrong["returned_entry_id"] == "product" != wrong["oracle_entry_id"]
    assert wrong["match_type"] == "semantic"
    assert wrong["similarity"] > THETA
    miss = observations["query_only_rotated", "product_paraphrase"]
    assert miss["returned_entry_id"] is None
    assert miss["match_type"] is None
    assert miss["similarity"] < THETA
    for query_id, _ in QUERIES:
        baseline = observations["baseline", query_id]
        joint = observations["both_rotated", query_id]
        assert joint["returned_entry_id"] == baseline["returned_entry_id"] == ORACLE[query_id]
        assert joint["similarity"] == pytest.approx(baseline["similarity"], abs=1e-7)
        assert joint["match_type"] == baseline["match_type"] == "semantic"
    assert not any(r["rejected_number_mismatch"] for r in report["observations"])


@pytest.mark.parametrize("scenario,rotate_entries,rotate_queries", SCENARIOS)
def test_exact_controls_bypass_encoder_and_are_separate(scenario, rotate_entries, rotate_queries):
    cache = build_cache(rotate_entries=rotate_entries, rotate_queries=rotate_queries)

    def forbidden_encoder(text):
        raise AssertionError("Exact lookup must not invoke an encoder")

    cache.encoder = forbidden_encoder
    for entry_id, text, _ in ENTRIES:
        result = cache.get(text)
        assert result.hit and result.match_type == "exact"
        assert result.entry.metadata["entry_id"] == entry_id
    report = run_example()
    controls = [r for r in report["exact_controls"] if r["scenario"] == scenario]
    assert len(controls) == report["exact_denominator_per_scenario"] == 2
    assert all(r["hit"] and r["match_type"] == "exact" and
               r["returned_entry_id"] == r["oracle_entry_id"] for r in controls)
