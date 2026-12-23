"""Paired runtime mechanism tests; never a real-model performance benchmark."""
from copy import deepcopy
import json
import socket

import pytest

from examples import cascade_policy_comparison_offline as example


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("offline example attempted network")
    monkeypatch.setattr(socket, "create_connection", fail)
    monkeypatch.setattr(socket.socket, "connect", fail)
    monkeypatch.setattr(socket.socket, "connect_ex", fail)


def test_real_runners_same_questions_fresh_generators(monkeypatch):
    seen = {"A": [], "B": []}
    for policy, name in (("A", "run_self_consistency_cascade"), ("B", "run_self_verify_cascade")):
        original = getattr(example, name)

        def spy(generator, prompt, _policy=policy, _original=original, **kwargs):
            seen[_policy].append((generator, prompt))
            if _policy == "A":
                assert kwargs == dict(k=3, min_votes=2, temperature=.7)
            return _original(generator, prompt, **kwargs)

        monkeypatch.setattr(example, name, spy)
    payload = example.run_example()
    assert len(payload["rows"]) == 12 and len(payload["paired"]) == 6
    assert [q for _, q in seen["A"]] == [q for _, q in seen["B"]]
    assert len({id(g) for group in seen.values() for g, _ in group}) == 12
    assert {r["final_tier"] for r in payload["rows"]} == {"local", "flash", "pro"}


def test_independent_dispatch_counts_totals_and_deltas():
    payload = example.run_example()
    expected = {"local_correct": (3, 2), "flash_correct": (6, 4),
                "pro_fallback_wrong": (9, 5), "missing_telemetry": (3, 2),
                "false_acceptance": (3, 2), "different_paths": (3, 4)}
    rows = {(r["id"], r["policy"]): r for r in payload["rows"]}
    for ledger in payload["dispatch_ledgers"]:
        row = rows[ledger["id"], ledger["policy"]]
        assert len(ledger["calls"]) == row["calls_count"] == expected[row["id"]][row["policy"] == "B"]
        for key in ("cost_usd", "latency_s"):
            values = [c["meta"].get(key) for c in ledger["calls"]]
            total = None if any(v is None for v in values) else sum(values)
            assert row[key] == total
    for pair in payload["paired"]:
        for key in ("calls_count", "cost_usd", "latency_s"):
            a, b = pair[f"A_{key}"], pair[f"B_{key}"]
            assert pair[f"delta_B_minus_A_{key}"] == (None if a is None or b is None else b-a)
    different = next(p for p in payload["paired"] if p["id"] == "different_paths")
    assert (different["A_final_tier"], different["B_final_tier"]) == ("local", "flash")
    assert different["delta_B_minus_A_cost_usd"] > 0
    assert different["delta_B_minus_A_latency_s"] > 0


def test_unknowns_strict_json_pandas_and_determinism():
    payload = example.run_example()
    assert payload == example.run_example()
    assert json.loads(json.dumps(payload, allow_nan=False)) == payload
    rows, paired = example.comparison_tables(payload)
    missing = rows[rows["id"] == "missing_telemetry"]
    assert all(v is None for v in missing["cost_usd"])
    assert all(v is None for v in missing["latency_s"])
    assert paired.loc[paired["id"] == "missing_telemetry", "delta_B_minus_A_cost_usd"].iloc[0] is None
    for summary, count in zip(payload["policy_summaries"], (27, 19)):
        assert summary["calls_count"] == count
        assert summary["cost_usd"] is summary["latency_s"] is None
    b = missing[missing["policy"] == "B"].iloc[0]
    assert b["known_cost_usd"] is b["known_latency_s"] is None
    assert b["unknown_cost_count"] == b["unknown_latency_count"] == 2


def test_acceptance_is_not_correctness_and_fallback_is_not_acceptance():
    rows = example.run_example()["rows"]
    for row in rows:
        if row["id"] == "false_acceptance":
            assert row["accepted_by_policy"] and not row["correct"]
            assert row["answer"] == "11" and row["synthetic_gold"] == "10"
        if row["id"] == "pro_fallback_wrong":
            assert not row["accepted_by_policy"] and not row["correct"]
            assert row["acceptance_reason"] == "pro_fallback"


@pytest.mark.parametrize("field", ["calls_count", "cost_usd", "latency_s"])
def test_independent_ledger_detects_bad_runner_aggregate(monkeypatch, field):
    original = example.run_self_consistency_cascade

    def corrupt(*args, **kwargs):
        result = deepcopy(original(*args, **kwargs))
        result[field] += 1
        return result

    monkeypatch.setattr(example, "run_self_consistency_cascade", corrupt)
    with pytest.raises(AssertionError, match=field):
        example.run_example()
