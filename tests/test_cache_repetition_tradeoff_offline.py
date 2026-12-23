import json
import socket
from hashlib import sha256

import pytest

from examples import cache_repetition_tradeoff_offline as example
from src.cache import extract_number_signature


@pytest.fixture(scope="module")
def report():
    return example.run_example()


def test_fixed_first_occurrences_and_paired_schedules(report):
    assert len(report["runs"]) == 6
    for level, schedule in example.SCHEDULES.items():
        assert tuple(dict.fromkeys(schedule)) == ("sum", "product", "difference")
        off, on = [r for r in report["runs"] if r["level"] == level]
        for run in (off, on):
            assert [r["question_id"] for r in run["records"]] == list(schedule)
        assert [r["request_id"] for r in off["records"]] == [r["request_id"] for r in on["records"]]


def test_every_hit_skips_generation_router_and_matches_ledger(report):
    for run in report["runs"]:
        rows, ledger = run["records"], run["call_ledger"]
        for row in rows:
            expected = 0 if row["cached"] else 1
            assert row["generation_count"] == row["router_calls"] == expected
            calls = [c for c in ledger if c["request_id"] == row["request_id"]]
            assert len(calls) == expected
            assert len(row["trace"]) == 1
            assert row["trace"][0]["step"] == ("cache_hit" if row["cached"] else "solve_cot")
            if calls:
                assert calls[0]["answer"] == row["answer"]
                assert calls[0]["question_id"] == row["question_id"]
        assert sum(r["generation_count"] for r in rows) == len(ledger) == run["summary"]["misses"]
        assert run["summary"]["cache_lookups"] == (len(rows) if run["cache_enabled"] else 0)


@pytest.mark.parametrize("level,n,false_hits", [("low", 5, 2), ("medium", 8, 5), ("high", 16, 13)])
def test_oracle_correctness_and_weighting(report, level, n, false_hits):
    off, on = [r for r in report["runs"] if r["level"] == level]
    assert off["summary"]["generation_count"] == n
    assert off["summary"]["request_weighted_correctness"] == 1
    assert off["summary"]["unique_question_weighted_correctness"] == 1
    s = on["summary"]
    assert s["generation_count"] == s["router_calls"] == s["cache_size"] == 2
    assert s["hits"] == n - 2
    assert s["true_hits"] == 1
    assert s["false_hits"] == false_hits
    assert s["request_weighted_correctness"] == pytest.approx(3 / n)
    assert s["unique_question_weighted_correctness"] == pytest.approx(2 / 3)
    for row in on["records"]:
        assert row["answer_correct"] == (row["answer"] == example.BY_ID[row["question_id"]]["gold"])
        if row["cached"]:
            assert row["entry_correct"] == row["answer_correct"]
            assert row["source_question_id"] == "sum"
            assert row["match_type"] == ("exact" if row["question_id"] == "sum" else "semantic")


def test_high_hit_rate_does_not_imply_high_correctness(report):
    enabled = [r["summary"] for r in report["runs"] if r["cache_enabled"]]
    assert enabled[-1]["hit_rate"] == 0.875
    assert enabled[-1]["request_weighted_correctness"] == 0.1875
    assert enabled[-1]["hit_rate"] > enabled[0]["hit_rate"]
    assert enabled[-1]["request_weighted_correctness"] < enabled[0]["request_weighted_correctness"]
    assert len({extract_number_signature(q["question"]) for q in example.QUESTIONS}) == 1


def test_metadata_unknown_and_fixture_hash(report):
    expected = sha256(json.dumps(report["fixture"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert report["fixture_sha256"] == expected
    assert report["provider_price_usd"] is None
    json.dumps(report, allow_nan=False)
    for run in report["runs"]:
        assert run["summary"]["observed_cost_usd"] is None
        assert run["summary"]["token_usage"] is None
        assert run["summary"]["model_latency_ms"] is None
        for row in run["records"]:
            assert row["cost_usd"] == (0 if row["cached"] else None)
            assert row["tokens_in"] == (0 if row["cached"] else None)
    for pair in report["paired"]:
        assert pair["generations_avoided"] == pair["requests"] - 2
        assert pair["real_cost_savings_usd"] is None


def test_each_cell_is_fresh():
    first = example.run_cell("high", enable_cache=True)
    second = example.run_cell("low", enable_cache=True)
    assert not first["records"][0]["cached"]
    assert not second["records"][0]["cached"]
    assert first["summary"]["generation_count"] == second["summary"]["generation_count"] == 2


def test_network_and_default_clients_denied():
    from src import llm_client
    from src.chains import chain

    with example.offline_only():
        for call in (lambda: socket.create_connection(("example.com", 443)),
                     lambda: socket.getaddrinfo("example.com", 443),
                     lambda: chain._default_client_factory("flash"),
                     lambda: llm_client.get_client("flash")):
            with pytest.raises(AssertionError, match="AP215 forbids"):
                call()
