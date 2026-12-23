from fractions import Fraction as F
from itertools import permutations, product
import socket

import pytest

from examples.self_consistency_wrong_answer_diversity_offline import (
    GOLD, OUTCOMES, enumerate_condition, fixture, run_example,
)
from src.routers.cascade import majority_consensus


def test_exact_reference_and_no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    result = run_example()
    expected = [(F(81, 125), F(44, 125), F(0)),
                (F(81, 125), F(26, 125), F(18, 125))]
    for summary, values in zip(result["summaries"], expected):
        assert tuple(F(summary["exact"][o]) for o in OUTCOMES) == values
        assert sum(summary[o] for o in OUTCOMES) == pytest.approx(1, abs=1e-12)
    assert run_example()["fixture_sha256"] == result["fixture_sha256"]


@pytest.mark.parametrize("condition,n", [("concentrated", 8), ("dispersed", 27)])
def test_exhaustive_iid_weights_correctness_and_helper_parity(condition, n):
    probs = fixture()[condition]
    rows = enumerate_condition(probs)
    assert len(rows) == n
    assert {r["votes"] for r in rows} == set(product(probs, repeat=3))
    assert sum(r["weight"] for r in rows) == 1
    for r in rows:
        assert r["weight"] == probs[r["votes"][0]] * probs[r["votes"][1]] * probs[r["votes"][2]]
        assert r["answer"] == majority_consensus(list(r["votes"]), min_votes=2)
    # All 8 correctness patterns match the SAME independent Bernoulli law.
    for pattern in product((False, True), repeat=3):
        mass = sum(r["weight"] for r in rows
                   if tuple(v == GOLD for v in r["votes"]) == pattern)
        assert mass == F(3, 5) ** sum(pattern) * F(2, 5) ** (3 - sum(pattern))


def test_wrong_label_permutation_and_renaming():
    baseline = enumerate_condition(fixture()["dispersed"])
    for labels in permutations(("70", "80")):
        rename = dict(zip(("10", "20"), labels)) | {GOLD: GOLD}
        renamed = enumerate_condition({rename[a]: p for a, p in fixture()["dispersed"].items()})
        lookup = {r["votes"]: r for r in renamed}
        for row in baseline:
            other = lookup[tuple(rename[a] for a in row["votes"])]
            assert (other["weight"], other["outcome"]) == (row["weight"], row["outcome"])


def test_noncanonical_labels_rejected():
    with pytest.raises(ValueError, match="normalized"):
        enumerate_condition({GOLD: F(3, 5), " 10 ": F(2, 5)})
