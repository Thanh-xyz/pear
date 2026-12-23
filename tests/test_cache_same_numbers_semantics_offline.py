import copy
from hashlib import sha256
import json
import socket
import urllib.request

import pytest

from examples.cache_same_numbers_semantics_offline import (
    THETA, canonical_json, fixture_cases, run_example,
)
from src.cache import extract_number_signature, normalize_math_text


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Network forbidden in AP236")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(urllib.request, "urlopen", blocked)


def test_main_pairs_preserve_ordered_numbers_and_meaning_controls():
    fixture = fixture_cases()
    bases = {e["entry_id"]: e["text"] for e in fixture["entries"]}
    kinds = set()
    for query in fixture["queries"]:
        kinds.add(query["kind"])
        base = bases[query["base_entry_id"]]
        assert normalize_math_text(query["text"]) not in {
            normalize_math_text(text) for text in bases.values()}
        same = extract_number_signature(query["text"]) == extract_number_signature(base)
        assert same == (query["kind"] != "number_control")
    assert {"paraphrase", "operator_change", "relation_reversal", "negation", "number_control"} <= kinds
    assert "tích" in fixture["queries"][1]["text"]
    assert "lớn hơn" in fixture["queries"][2]["text"]
    assert "không" in fixture["queries"][3]["text"]
    assert fixture["threshold"] == THETA == 0.95


def test_synthetic_false_hits_survive_guard_and_number_control_is_blocked():
    report = run_example()
    for row, expected in zip(report["rows"], [(1, 4, 1, 5), (1, 3, 2, 4)]):
        correct, wrong, miss, hits = expected
        assert (row["correct_entry_hits"], row["wrong_entry_hits"], row["misses"]) == (correct, wrong, miss)
        assert row["total_queries"] == correct + wrong + miss == 6
        assert row["precision_numerator"] == correct
        assert row["precision_denominator"] == hits
        assert row["correct_hit_precision"] == correct / hits
    enabled = {r["query_id"]: r for r in report["observations"] if r["require_same_numbers"]}
    for query_id in ("operator", "relation", "negation"):
        assert enabled[query_id]["outcome"] == "wrong_entry_hits"
        assert enabled[query_id]["match_type"] == "semantic"
        assert enabled[query_id]["relevant_entry_ids"] == []
        assert not enabled[query_id]["rejected_number_mismatch"]
    assert enabled["changed_number"]["outcome"] == "misses"
    assert enabled["changed_number"]["rejected_number_mismatch"]
    assert enabled["low_similarity"]["outcome"] == "misses"
    assert len(report["exact_controls"]) == 6
    assert report["exact_denominator_per_guard"] == 3
    for row in report["exact_controls"]:
        assert row["hit"] and row["match_type"] == "exact"
        assert row["returned_entry_id"] == row["expected_entry_id"]


def test_hash_round_trip_determinism_and_nonmutation(tmp_path):
    fixture = fixture_cases()
    before = copy.deepcopy(fixture)
    path = tmp_path / "fixture.json"
    path.write_text(canonical_json(fixture), encoding="utf-8")
    loaded = json.loads(path.read_text(encoding="utf-8"))
    report = run_example(loaded)
    assert fixture == loaded == before
    assert report == run_example(fixture) == json.loads(canonical_json(report))
    assert report["fixture_sha256"] == sha256(path.read_bytes()).hexdigest()
    assert report["fixture_json_round_trip"] and report["fixture_unchanged"]
    fixture_cases()["queries"].clear()
    assert fixture_cases() == before


def test_oracle_is_not_inferred_from_cosine_or_answers():
    fixture = fixture_cases()
    baseline = run_example(fixture)
    fixture["queries"][1]["relevant_entry_ids"] = ["sum", "less"]
    changed = run_example(fixture)
    for guard in (False, True):
        old = next(r for r in baseline["observations"] if r["query_id"] == "operator" and r["require_same_numbers"] == guard)
        new = next(r for r in changed["observations"] if r["query_id"] == "operator" and r["require_same_numbers"] == guard)
        assert old["returned_entry_id"] == new["returned_entry_id"] == "sum"
        assert old["similarity"] == new["similarity"]
        assert old["outcome"] == "wrong_entry_hits"
        assert new["outcome"] == "correct_entry_hits"


def test_no_hit_precision_is_null_and_network_guard_is_active():
    fixture = fixture_cases()
    fixture["queries"] = [fixture["queries"][4]]
    for row in run_example(fixture)["rows"]:
        assert row["precision_denominator"] == 0
        assert row["correct_hit_precision"] is None
    with pytest.raises(AssertionError, match="Network forbidden"):
        socket.create_connection(("example.invalid", 443))
