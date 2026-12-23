"""Offline corpus sensitivity regression: no real encoder or network allowed."""
import socket
from unittest.mock import Mock

import pytest

from examples.cache_distractor_offline import (
    CORPORA, ENTRIES, QUERIES, THETA, compatible_pairs, run_example,
)
from eval.cache_eval import evaluate_cache_thresholds
from src.cache import SemanticCache


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    forbidden = Mock(side_effect=AssertionError("Network/real encoder forbidden"))
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    original_init = SemanticCache.__init__

    def guarded_init(self, **kwargs):
        assert kwargs.get("encoder") is None
        original_init(self, **{**kwargs, "encoder": forbidden})

    monkeypatch.setattr(SemanticCache, "__init__", guarded_init)
    yield
    forbidden.assert_not_called()


def test_nested_corpus_reduces_precision_with_fixed_queries_and_theta():
    before = (ENTRIES, QUERIES, CORPORA)
    report = run_example()
    empty, baseline, distractor = report["rows"]
    assert [r["cache_size"] for r in report["rows"]] == [0, 2, 3]
    assert set(CORPORA[0][1]) < set(CORPORA[1][1]) < set(CORPORA[2][1])
    assert all(r["theta"] == THETA and r["total_queries"] == 4
               and r["require_same_numbers"] for r in report["rows"])
    assert empty["correct_hit_precision"] is None
    assert empty["evaluated_hits"] == 0 and empty["misses"] == 4
    for row, counts in ((baseline, (2, 0, 2, 1.0)), (distractor, (1, 1, 2, 0.5))):
        assert (row["correct_entry_hits"], row["wrong_entry_hits"], row["misses"],
                row["correct_hit_precision"]) == counts
        assert row["false_hits"] == 0
        assert row["correct_hit_precision_denominator"] == row["evaluated_hits"] == 2
        assert row["total_queries"] == row["evaluated_hits"] + row["misses"]
    assert baseline["correct_hit_precision"] > distractor["correct_hit_precision"]
    assert before == (ENTRIES, QUERIES, CORPORA)
    assert run_example() == report  # No latency/randomness in the demo output.


def test_public_lookup_details_numbers_and_no_ties():
    observations = {(o["corpus"], o["query"]): o for o in run_example()["observations"]}
    base = observations["baseline", "paraphrase"]
    noisy = observations["with_distractor", "paraphrase"]
    assert base["returned"] == "sum" and base["match_type"] == "semantic"
    assert base["similarity"] == pytest.approx(0.96)
    assert noisy["returned"] == "distractor" and noisy["match_type"] == "semantic"
    assert noisy["similarity"] == pytest.approx(1.0)
    assert noisy["similarity"] > base["similarity"] > THETA
    assert (base["answer"], noisy["answer"], noisy["tier"]) == ("3", "2", "local")
    for name in ("baseline", "with_distractor"):
        blocked = observations[name, "changed_number"]
        assert blocked["outcome"] == "miss" and blocked["rejected_number_mismatch"]
        assert blocked["similarity"] > THETA and blocked["returned"] is None
        miss = observations[name, "unrelated_miss"]
        assert miss["outcome"] == "miss" and miss["similarity"] == 0
        assert not miss["rejected_number_mismatch"]


def test_existing_evaluator_agrees_on_compatible_full_corpus():
    report = run_example()
    reference = evaluate_cache_thresholds(
        compatible_pairs(), thresholds=(THETA,), require_same_numbers_options=(True,),
    )[0]
    assert report["evaluation_protocol"] == "shared_cache_pair_target"
    for field, value in report["evaluator_crosscheck"].items():
        assert reference[field] == report["rows"][-1][field] == value
    assert reference["precision"] == 1.0  # Legacy excludes the wrong-entry hit.
    assert reference["correct_hit_precision"] == 0.5
