"""AP347: test invariants without promising a NumPy tie-break order."""
from hashlib import sha256
from itertools import permutations

import pytest

from examples.cache_tied_candidates_offline import (
    THRESHOLDS, canonical_json, fixture_cases, reference_abstain, run_example,
)
from src.cache import extract_number_signature


def test_fixture_is_nonexact_same_numbers_and_locked_before_replay():
    fixture = fixture_cases()
    before = canonical_json(fixture)
    query = fixture["query"]
    assert query["reference_answer"] == "11"
    for case in fixture["cases"]:
        texts = [entry["text"] for entry in case["entries"]] + [query["text"]]
        assert len({" ".join(text.split()) for text in texts}) == len(texts)
        assert {extract_number_signature(text) for text in texts} == {("3", "8")}
    tied = fixture["cases"][0]["entries"]
    assert tied[0]["vector"] == tied[1]["vector"] == query["vector"]
    assert len({entry["answer"] for entry in tied}) == 2
    report = run_example()
    assert canonical_json(fixture) == before
    assert report["fixture_sha256"] == sha256(before.encode()).hexdigest()


@pytest.mark.parametrize("theta", THRESHOLDS)
def test_all_permutations_record_actual_lookup_and_reference(theta):
    fixture = fixture_cases()
    report = run_example()
    for case in fixture["cases"]:
        group = [row for row in report["observations"]
                 if row["case"] == case["id"] and row["theta"] == theta]
        assert {tuple(row["insertion_order"]) for row in group} == set(
            permutations(entry["id"] for entry in case["entries"]))
        entries = {entry["id"]: entry for entry in case["entries"]}
        for row in group:
            assert row["hit"] and row["match_type"] == "semantic"
            assert not row["rejected_number_mismatch"]
            assert row["similarity"] == pytest.approx(1.0)
            # Deliberately do not require a specific tied winner or order flip.
            assert row["selected_entry"] in row["reference"]["top_ids"]
            assert row["answer"] == entries[row["selected_entry"]]["answer"]
            assert row["outcome"] == ("correct_hit" if row["answer"] == "11" else "wrong_hit")
            if case["id"] == "conflicting_tie":
                assert row["reference"]["decision"] == "abstain_conflict"
                assert row["reference"]["answer"] is None
                assert row["reference_correct"] is None
                assert len(row["reference"]["top_ids"]) == 2
            else:
                assert row["outcome"] == "correct_hit"
                assert row["reference"]["answer"] == "11"
            if case["id"] == "unique_maximum":
                assert row["selected_entry"] == "sum"
                assert row["reference"]["top_ids"] == ["sum"]


def test_coverage_denominators_never_count_abstention_as_correct():
    report = run_example()
    assert len(report["observations"]) == 18
    assert len(report["rows"]) == 18
    for row in report["rows"]:
        assert row["queries"] == 2
        assert row["correct_hits"] + row["wrong_hits"] == row["answered"]
        assert row["answered"] + row["abstentions"] + row["misses"] == row["queries"]
        if row["case"] == "conflicting_tie" and row["policy"] == "example_abstain":
            assert row["coverage"] == 0
            assert row["abstentions"] == 2
            assert row["correct_hits"] == 0
            assert row["precision"] is None
        else:
            assert row["coverage"] == 1
            assert row["abstentions"] == 0


def test_reference_uses_neither_gold_nor_lower_scoring_conflicts():
    fixture = fixture_cases()
    query = {**fixture["query"], "reference_answer": "deliberately wrong oracle"}
    unique = fixture["cases"][2]["entries"]
    assert reference_abstain(unique, query, 0.9)["answer"] == "11"
    tied = fixture["cases"][0]["entries"]
    assert reference_abstain(tied, query, 0.9)["decision"] == "abstain_conflict"
    changed_numbers = {**query, "text": "Cộng 3 với 9"}
    assert reference_abstain(tied, changed_numbers, 0.9)["decision"] == "miss"
    orthogonal = [{**entry, "vector": [0.0, 1.0]} for entry in tied]
    assert reference_abstain(orthogonal, query, 0.9)["decision"] == "miss"
