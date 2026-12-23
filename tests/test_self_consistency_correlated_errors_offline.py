"""Network-denied, immutable-fixture checks for the matched dependence control."""
from collections import Counter
from copy import deepcopy
import hashlib
import socket

import pytest

from examples import self_consistency_correlated_errors_offline as example


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("network is forbidden in AP202")
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)


def test_matched_marginals_different_joint_errors():
    output = example.run_example()
    a, b = [s["local_dependence"] for s in output["summaries"]]
    assert a["correct_by_position"] == b["correct_by_position"] == [2, 2, 2]
    assert a["position_denominator"] == b["position_denominator"] == 8
    assert a["both_wrong_by_pair"] == [4, 4, 4]
    assert b["both_wrong_by_pair"] == [6, 6, 6]
    assert a["same_wrong_by_pair"] == [0, 0, 0]
    assert b["same_wrong_by_pair"] == [4, 4, 4]


def test_real_cascade_wrong_agreement_and_escalation():
    output = example.run_example()
    dispersed, concentrated = output["summaries"]
    for s, correct, wrong, escalated, calls, cost, latency in (
        (dispersed, 7, 0, 8, 51, .564, 84),
        (concentrated, 3, 4, 2, 33, .384, 48),
    ):
        for name, count in (("accepted_correct", correct), ("accepted_wrong", wrong),
                            ("escalated", escalated), ("fallback", 1)):
            assert s[name] == {"count": count, "denominator": 8, "rate": count / 8}
        assert s["wrong_given_accepted"]["denominator"] == 7
        assert s["calls_count"] == calls
        assert s["cost_usd"] == pytest.approx(cost)
        assert s["latency_s"] == latency
    for row in output["rows"]:
        result = row["result"]
        trace = result["trace"]
        counts = Counter(step["tier"] for step in trace)
        assert result["calls_count"] == len(trace) == sum(row["calls_by_tier"].values())
        for tier, count in counts.items():
            assert count == 3
            assert row["calls_by_tier"][tier] == count
        for field in ("cost_usd", "latency_s"):
            assert result[field] == pytest.approx(sum(step[field] for step in trace))
        assert row["correct"] == (result["answer"] == row["gold"])
        if row["fallback"]:
            assert row["id"] == "q7" and result["answer"] == "42"
            assert not row["accepted_correct"]


def test_same_downstream_schedule_and_no_fixture_mutation(monkeypatch):
    fixture = example.fixed_fixture()
    snapshot = deepcopy(fixture)
    monkeypatch.setattr(example, "fixed_fixture", lambda: fixture)
    first = example.run_example()
    assert fixture == snapshot
    assert first == example.run_example()
    assert fixture == snapshot
    assert first["fixture_sha256"] == hashlib.sha256(
        example.canonical_json(snapshot).encode()).hexdigest()
    assert fixture["k"] == 3 and fixture["min_votes"] == 2
    for row in first["rows"]:
        schedule = next(s for s in fixture["schedules"] if s["id"] == row["id"])
        for tier in ("flash", "pro"):
            steps = [s for s in row["result"]["trace"] if s["tier"] == tier]
            if steps:
                assert [s["response"] for s in steps] == schedule[tier]
        for step in row["result"]["trace"]:
            for key, value in fixture["metadata_by_tier"][step["tier"]].items():
                assert step[key] == value
