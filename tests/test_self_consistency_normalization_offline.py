"""Independent cluster/pair accounting against public singleton observations."""
from collections import Counter
from itertools import combinations
import json
import socket

import pytest

from examples import self_consistency_normalization_offline as example
from src.routers.cascade import majority_consensus


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)


def test_clusters_and_pairs_independently():
    result = example.run_example()
    assert result["summary"]["scenario_count"] == 7
    assert result["summary"]["vote_count"] == 21
    for scenario, row in zip(example.fixed_fixture()["scenarios"], result["scenarios"]):
        votes = scenario["votes"]
        probes = {v["vote_id"]: majority_consensus([v["raw_response"]], min_votes=1) for v in votes}
        counts = Counter(a for a in probes.values() if a is not None)
        assert {c["normalized_answer"]: c["size"] for c in row["clusters"]} == dict(counts)
        for cluster in row["clusters"]:
            assert cluster["members"] == sorted(i for i, a in probes.items() if a == cluster["normalized_answer"])
        merges, splits, excluded = [], [], []
        for a, b in combinations(votes, 2):
            pair = sorted([a["vote_id"], b["vote_id"]])
            x, y = probes[a["vote_id"]], probes[b["vote_id"]]
            if x is None or y is None:
                excluded.append(pair)
            elif x == y and a["oracle_equivalence_class"] != b["oracle_equivalence_class"]:
                merges.append(pair)
            elif x != y and a["oracle_equivalence_class"] == b["oracle_equivalence_class"]:
                splits.append(pair)
        assert row["false_merge_pairs"] == sorted(merges)
        assert row["false_split_pairs"] == sorted(splits)
        assert row["excluded_pairs"] == sorted(excluded)
        assert row["false_merge_count"] == len(merges)
        assert row["false_split_count"] == len(splits)
        qualifying = [a for a, count in counts.items() if count >= 2]
        assert len(qualifying) <= 1
        assert row["consensus"] == (qualifying[0] if qualifying else None)


def test_literal_oracles_and_known_boundaries():
    rows = {r["scenario_id"]: r for r in example.run_example()["scenarios"]}
    assert rows["presentation"]["consensus"] == "42"
    assert rows["presentation"]["false_split_count"] == 0
    assert rows["numeric_notation"]["false_split_count"] == 3
    assert rows["sign"]["false_split_count"] == 1
    assert rows["units"]["consensus"] == "5cm"
    assert rows["percent"]["false_merge_count"] == 2
    assert rows["percent"]["consensus"] == "50"
    assert len(rows["empty_unparseable"]["excluded_vote_ids"]) == 2
    assert rows["empty_unparseable"]["votes"][2]["normalized_answer"] is not None
    assert rows["no_majority"]["consensus"] is None


def test_ids_and_pairs_survive_reversal():
    for scenario in example.fixed_fixture()["scenarios"]:
        forward = example.analyze_scenario(scenario)
        backward = example.analyze_scenario(dict(scenario, votes=list(reversed(scenario["votes"]))))
        for key in ("clusters", "excluded_vote_ids", "excluded_pairs", "false_merge_pairs", "false_split_pairs", "consensus"):
            assert forward[key] == backward[key]
        assert {v["vote_id"]: v for v in forward["votes"]} == {v["vote_id"]: v for v in backward["votes"]}


def test_oracle_not_derived_from_production(monkeypatch):
    before = example.fixed_fixture()
    monkeypatch.setattr(example, "majority_consensus", lambda *a, **kw: "forced")
    assert example.fixed_fixture() == before
    assert example.run_example()["input_sha256"]


def test_reproducible_strict_json():
    left, right = example.run_example(), example.run_example()
    assert left == right
    assert json.loads(json.dumps(left, allow_nan=False)) == left
    assert len(left["input_sha256"]) == 64
    assert left["cost_usd"] is left["latency_s"] is None
