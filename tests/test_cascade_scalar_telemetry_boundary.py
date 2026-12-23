"""AP462: scalar measurement failures cannot change valid offline decisions."""
from fractions import Fraction
import json

import numpy as np
import pytest

from src.routers.cascade import run_self_consistency_cascade, run_self_verify_cascade


CASES = [
    (run_self_consistency_cascade, ["42", "42", "7"], ["local"] * 3),
    (run_self_consistency_cascade, ["1", "2", "3", "42", "42", "7"],
     ["local"] * 3 + ["flash"] * 3),
    (run_self_verify_cascade, ["42", "CÓ"], ["local"] * 2),
    (run_self_verify_cascade, ["1", "KHÔNG", "2", "maybe", "42"],
     ["local", "local", "flash", "flash", "pro"]),
]
POSITIONS = [(case, index) for case, (_, texts, _) in enumerate(CASES)
             for index in range(len(texts))]
INVALID = [
    pytest.param(10**10000, id="huge-int"),
    pytest.param(Fraction(10**10000, 3), id="huge-real"),
    pytest.param(-10**10000, id="huge-negative-int"),
    pytest.param(True, id="bool"),
    pytest.param(np.bool_(False), id="numpy-bool"),
    pytest.param("0.5", id="string"),
    pytest.param(float("nan"), id="nan"),
    pytest.param(float("inf"), id="infinity"),
    pytest.param(float("-inf"), id="negative-infinity"),
    pytest.param(-.5, id="negative"),
    pytest.param(None, id="missing"),
]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP462 must remain offline")
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def run_case(case, metadata):
    helper, texts, tiers = CASES[case]
    calls = []

    def generate_fn(**kwargs):
        index = len(calls)
        calls.append(kwargs)
        return texts[index], metadata(index)

    result = helper(generate_fn, " q ")
    assert result["answer"] == "42"
    assert result["tiers_invoked"] == tiers
    assert result["final_tier"] == tiers[-1]
    assert result["calls_count"] == len(texts)
    return result, calls


@pytest.mark.parametrize("case,index", POSITIONS)
@pytest.mark.parametrize("field", ["cost_usd", "latency_s"])
@pytest.mark.parametrize("bad", INVALID)
def test_invalid_scalar_at_every_generation_and_verification(case, index, field, bad):
    def metadata(i):
        values = {"cost_usd": .125, "latency_s": .5}
        if i == index:
            values[field] = bad
        return values

    actual, calls = run_case(case, metadata)
    baseline, expected_calls = run_case(case, lambda i: {"cost_usd": .125, "latency_s": .5})
    assert calls == expected_calls
    n = len(calls)
    assert actual["trace"][index][field] is actual[field] is None
    if field == "latency_s":
        assert actual["known_latency_s"] == .5 * (n - 1)
        assert actual["unknown_latency_count"] == 1
        assert actual["cost_usd"] == .125 * n
    else:
        assert actual["unknown_latency_count"] == 0
        assert actual["latency_s"] == actual["known_latency_s"] == .5 * n
    json.dumps(actual, allow_nan=False)
    # Restore only accounting fields: decisions, verdicts and prompts must match.
    actual["trace"][index][field] = baseline["trace"][index][field]
    for name in (field, "known_latency_s", "unknown_latency_count"):
        actual[name] = baseline[name]
    assert actual == baseline


@pytest.mark.parametrize("case", range(len(CASES)))
@pytest.mark.parametrize("value", [0, 0., np.float64(0), Fraction(1, 4)])
def test_representable_observations_including_zero_remain_known(case, value):
    result, calls = run_case(case, lambda i: {"cost_usd": value, "latency_s": value})
    expected = float(value) * len(calls)
    assert result["cost_usd"] == result["latency_s"] == result["known_latency_s"] == expected
    assert result["unknown_latency_count"] == 0


@pytest.mark.parametrize("case", range(len(CASES)))
def test_all_unrepresentable_observations_are_unknown_not_zero(case):
    result, calls = run_case(case, lambda i: {"cost_usd": 10**10000, "latency_s": 10**10000})
    assert result["cost_usd"] is result["latency_s"] is result["known_latency_s"] is None
    assert result["unknown_latency_count"] == len(calls)
    assert all(step["cost_usd"] is step["latency_s"] is None for step in result["trace"])
