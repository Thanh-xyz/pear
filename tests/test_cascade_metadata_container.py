"""Metadata container boundary, entirely offline with scripted generators."""
from collections.abc import Mapping
from types import MappingProxyType

import numpy as np
import pytest

from src.routers.cascade import (
    run_self_consistency_cascade,
    run_self_verify_cascade,
)


class NoTruthMapping(Mapping):
    """A valid read-only Mapping need not support truth testing."""

    def __init__(self, values):
        self.values = values

    def __getitem__(self, key):
        return self.values[key]

    def __iter__(self):
        return iter(self.values)

    def __len__(self):
        return len(self.values)

    def __bool__(self):
        raise AssertionError("metadata must not be truth tested")


CASES = [
    (run_self_consistency_cascade, ["1", "2", "3", "4", "5", "6", "42", "42", "7"],
     ["local"] * 3 + ["flash"] * 3 + ["pro"] * 3),
    (run_self_verify_cascade, ["1", "KHÔNG", "2", "maybe", "42"],
     ["local", "local", "flash", "flash", "pro"]),
]
INVALID = [[], [1], "", "metadata", False, True, 0, 1, .5, 1j,
           (), (1,), set(), np.bool_(False)]
ERROR = "metadata must be a Mapping or None"


@pytest.mark.parametrize("bad", INVALID)
@pytest.mark.parametrize("case_index,position", [
    (case_index, position)
    for case_index, (_, responses, _) in enumerate(CASES)
    for position in range(len(responses))
])
def test_invalid_metadata_stops_at_exact_response(bad, case_index, position):
    helper, responses, tiers = CASES[case_index]
    calls = []

    def generate_fn(**kwargs):
        index = len(calls)
        calls.append(kwargs)
        assert index <= position, "dispatch after invalid metadata"
        response = responses[index]
        # A positive verdict with bad metadata must not become success.
        if helper is run_self_verify_cascade and index == position and index in (1, 3):
            response = "CÓ"
        return response, bad if index == position else {"cost_usd": .1, "latency_s": .25}

    with pytest.raises(TypeError) as error:
        helper(generate_fn, "q")
    assert str(error.value) == ERROR
    assert [call["tier"] for call in calls] == tiers[:position + 1]


@pytest.mark.parametrize("helper,responses,tiers", CASES)
@pytest.mark.parametrize("metadata", [None, {}, MappingProxyType({}), NoTruthMapping({})])
def test_missing_values_are_unknown_not_zero(helper, responses, tiers, metadata):
    outputs = iter(responses)
    result = helper(lambda **kwargs: (next(outputs), metadata), "q")
    assert result["answer"] == "42"
    assert result["tiers_invoked"] == tiers
    assert result["calls_count"] == result["unknown_latency_count"] == len(responses)
    assert result["cost_usd"] is result["latency_s"] is result["known_latency_s"] is None
    assert all(step["cost_usd"] is step["latency_s"] is None for step in result["trace"])


@pytest.mark.parametrize("helper,responses,tiers", CASES)
@pytest.mark.parametrize("factory", [dict, MappingProxyType, NoTruthMapping])
def test_read_only_mapping_preserves_exact_trace_and_totals(helper, responses, tiers, factory):
    def run(metadata_factory):
        calls = []

        def generate_fn(**kwargs):
            index = len(calls)
            calls.append(kwargs)
            return responses[index], metadata_factory({"cost_usd": .125, "latency_s": .5})

        return helper(generate_fn, " q "), calls

    expected, expected_calls = run(dict)
    result, calls = run(factory)
    assert result == expected
    assert calls == expected_calls
    assert result["tiers_invoked"] == tiers
    assert result["cost_usd"] == .125 * len(responses)
    assert result["latency_s"] == result["known_latency_s"] == .5 * len(responses)
    assert result["unknown_latency_count"] == 0


@pytest.mark.parametrize("helper,responses", [
    (run_self_consistency_cascade, ["42", "42", "7"]),
    (run_self_verify_cascade, ["42", "CÓ"]),
])
def test_valid_none_metadata_preserves_early_acceptance(helper, responses):
    outputs = iter(responses)
    result = helper(lambda **kwargs: (next(outputs), None), "q")
    assert result["answer"] == "42"
    assert result["final_tier"] == "local"
    assert result["calls_count"] == len(responses)
    assert result["cost_usd"] is result["latency_s"] is None
