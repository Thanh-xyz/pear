"""Offline container validation without changing individual vote semantics."""
from collections import UserDict

import pytest

from src.routers import cascade


@pytest.mark.parametrize("responses", [
    "111", "", b"111", b"", bytearray(b"111"), bytearray(),
    {"11": "response", "22": "response"}, {}, UserDict({"11": "response"}),
    UserDict(), None,
])
def test_invalid_container_rejected_before_extraction(monkeypatch, responses):
    def forbidden(_):
        pytest.fail("invalid container reached answer extraction")

    monkeypatch.setattr(cascade, "_answer", forbidden)
    with pytest.raises(TypeError, match="responses must be a container"):
        cascade.majority_consensus(responses)


def test_repeated_digits_cannot_be_character_votes():
    with pytest.raises(TypeError, match="responses"):
        cascade.majority_consensus("111")
    assert cascade.majority_consensus(["111"]) is None
    assert cascade.majority_consensus(["111", "111"]) == "111"


@pytest.mark.parametrize("container", [list, tuple])
@pytest.mark.parametrize("votes,threshold,expected", [
    ([], 2, None),
    (["11", "11", "22"], 2, "11"),
    (["11", "22"], 2, None),
    (["11"], 1, "11"),
    ([None, "", " ", 111, b"11", {}, "11", "11"], 2, "11"),
    ([None, "", " ", 111], 2, None),
    (["11", "22", "22", "11"], 2, "11"),
    (["22", "11", "11", "22"], 2, "22"),
])
def test_valid_containers_preserve_vote_policy(container, votes, threshold, expected):
    assert cascade.majority_consensus(container(votes), min_votes=threshold) == expected


def test_existing_iterator_support_is_preserved():
    assert cascade.majority_consensus(iter(["11", "11", "22"])) == "11"


@pytest.mark.parametrize("threshold", [True, 0, -1, 2.0])
def test_min_votes_validation_is_unchanged(threshold):
    with pytest.raises(ValueError, match="min_votes must be a positive integer"):
        cascade.majority_consensus(["11", "11"], min_votes=threshold)
