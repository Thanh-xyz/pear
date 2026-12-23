"""Network-blocked repeatability, denominator, provenance and accounting checks."""
from copy import deepcopy
from hashlib import sha256
import json
import socket

import pytest

from examples import llm_judge_repeatability_offline as demo
import src.routers.llm_router as runtime


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network/default client forbidden")
    monkeypatch.setattr(socket.socket, "connect", fail)
    monkeypatch.setattr(socket, "create_connection", fail)
    monkeypatch.setattr(runtime, "_default_client_factory", fail)


def test_pairs_and_failure_denominators():
    r = demo.run_experiment()
    c = r["comparison"]
    assert c["all_pairs_denominator"] == 18
    assert c["valid_rating_pairs_denominator"] == 13
    assert c["excluded_invalid_rating_pairs"] == 5
    assert c["difficulty_agreements_valid"] == 8
    assert c["difficulty_agreement_rate_valid"] == 8 / 13
    assert c["routing_agreements_all"] == 15
    assert c["routing_agreement_rate_all"] == 15 / 18
    assert c["both_fallback_pairs"] == 3
    per = r["by_id"]
    assert per["same-tier"]["difficulty_agreements_valid"] == 1
    assert per["same-tier"]["routing_agreements_all"] == 3
    assert per["different-tier"]["routing_agreements_all"] == 0
    assert per["partial-parse"]["valid_rating_pairs_denominator"] == 1
    assert per["partial-parse"]["routing_agreements_all"] == 3
    assert per["all-parse"]["difficulty_agreement_rate_valid"] is None
    assert per["all-parse"]["difficulty_agreements_valid"] == 0
    assert per["all-parse"]["routing_agreements_all"] == 3
    assert demo.agreement([])["routing_agreement_rate_all"] is None


def test_real_router_calls_prompts_and_schedule(monkeypatch):
    original = runtime.LLMRouter.route_with_telemetry
    seen = []

    def spy(self, questions, threshold):
        seen.append((id(self), self.router_tier, threshold))
        return original(self, questions, threshold)

    monkeypatch.setattr(runtime.LLMRouter, "route_with_telemetry", spy)
    r = demo.run_experiment()
    assert len(seen) == 18 and len(set(seen)) == 1
    assert len(r["ledger"]) == len(r["records"]) == 18
    assert len({(c["id"], c["repeat"]) for c in r["ledger"]}) == 18
    for call, row in zip(r["ledger"], r["records"], strict=True):
        assert call["id"] == row["id"] and call["repeat"] == row["repeat"]
        expected = demo.SCHEDULE[row["id"]][row["repeat"]]
        assert call["response_sha256"] == demo.digest(expected)
        for field in (*demo.MEASUREMENTS, "latency_s"):
            assert row[field] == expected[field]
    for q in demo.QUERIES:
        hashes = {c["prompt_sha256"] for c in r["ledger"] if c["id"] == q["id"]}
        expected = sha256(runtime.build_difficulty_prompt(q["question"], examples=demo.EXAMPLES).encode()).hexdigest()
        assert hashes == {expected}


def test_overhead_all_repeats_unknown_not_zero():
    o = demo.run_experiment()["overhead"]
    assert o["n_calls"] == o["fallback_denominator"] == 18
    assert o["fallback_count"] == o["parse_error_count"] == 4
    assert o["input_tokens"]["known_subtotal"] == 1530
    assert o["output_tokens"]["known_subtotal"] == 90
    assert o["cost_usd"]["known_subtotal"] == pytest.approx(.09)
    for field in ("cost_usd", "input_tokens", "output_tokens"):
        assert o[field]["known_count"] == 15
        assert o[field]["unknown_count"] == 3
        assert o[field]["strict_total"] is None
    assert o["thinking_tokens"] == {"known_count": 0, "unknown_count": 18,
                                     "known_subtotal": None, "strict_total": None}
    empty = demo.summarize_overhead([])
    assert empty["cost_usd"]["strict_total"] is None


def test_order_invariance_manifest_and_isolation():
    before = deepcopy(demo.SCHEDULE)
    result = demo.run_experiment()
    ids = [q["id"] for q in demo.QUERIES]
    assert demo.run_experiment(query_order=ids[::-1], repeat_order=[2, 0, 1]) == result
    assert demo.run_experiment(query_order=ids[2:] + ids[:2]) == result
    assert demo.SCHEDULE == before
    m = result["manifest"]
    assert m["seed"] == 233
    assert m["schedule_sha256"] == demo.digest(m["schedule"]) == demo.digest(before)
    assert m["questions_sha256"] == demo.digest(m["questions"])
    assert m["few_shot_sha256"] == demo.digest(m["few_shot"])
    encoded = json.dumps(result, allow_nan=False)
    assert json.dumps(json.loads(encoded), allow_nan=False) == encoded
    result["manifest"]["schedule"]["stable"][0]["text"] = "mutated"
    assert demo.SCHEDULE == before
    assert demo.run_experiment()["manifest"]["schedule"] == before


@pytest.mark.parametrize("kwargs", [
    {"query_order": []}, {"query_order": ["stable"] * 6},
    {"query_order": ["missing"] * 6}, {"repeat_order": [0, 1]},
    {"repeat_order": [0, 0, 0]}, {"repeat_order": [0, 1, 3]},
])
def test_invalid_scope(kwargs):
    with pytest.raises(ValueError):
        demo.run_experiment(**kwargs)
