"""AP413: synthetic generator accounting; no provider measurements or API calls."""
import json
from collections.abc import Mapping
from types import MappingProxyType

import pytest

from src.routers.cascade import run_self_consistency_cascade, run_self_verify_cascade


class NoTruthMapping(Mapping):
    def __init__(self, values):
        self.values = values

    def __getitem__(self, key):
        return self.values[key]

    def __iter__(self):
        return iter(self.values)

    def __len__(self):
        return len(self.values)

    def __bool__(self):
        raise AssertionError("do not truth-test metadata containers")


CASES = [
    (run_self_consistency_cascade,
     ["1", "2", "3", "4", "5", "6", "42", "42", "7"],
     ["local"] * 3 + ["flash"] * 3 + ["pro"] * 3),
    (run_self_verify_cascade, ["1", "KHÔNG", "2", "maybe", "42"],
     ["local", "local", "flash", "flash", "pro"]),
    (run_self_consistency_cascade, ["42", "42", "7"], ["local"] * 3),
    (run_self_verify_cascade, ["42", "CÓ"], ["local"] * 2),
]
POSITIONS = [(case, index) for case, (_, texts, _) in enumerate(CASES)
             for index in range(len(texts))]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP413 must remain offline")
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def run_case(case, metadata):
    helper, texts, _ = CASES[case]
    calls = []

    def generate_fn(**kwargs):
        index = len(calls)
        calls.append(kwargs)
        return texts[index], metadata(index)

    return helper(generate_fn, "q"), calls


@pytest.mark.parametrize("case,index", POSITIONS)
@pytest.mark.parametrize("flag", ["usage_missing", "prior_attempt_usage_unknown", "both"])
@pytest.mark.parametrize("location", ["flat", "extra"])
@pytest.mark.parametrize("cost", [0, .02])
def test_unknown_at_every_generation_and_verification(case, index, flag, location, cost):
    flags = ({"usage_missing": True, "prior_attempt_usage_unknown": True}
             if flag == "both" else {flag: True})

    def metadata(i):
        meta = {"cost_usd": cost, "latency_s": .25}
        if i == index:
            meta.update(flags if location == "flat" else {"extra": flags})
        return meta

    actual, calls = run_case(case, metadata)
    baseline, expected_calls = run_case(case, lambda i: {"cost_usd": cost, "latency_s": .25})
    assert calls == expected_calls
    assert actual["tiers_invoked"] == CASES[case][2]
    assert actual["calls_count"] == len(calls) == len(CASES[case][1])
    assert actual["trace"][index]["cost_usd"] is actual["cost_usd"] is None
    assert baseline["cost_usd"] == pytest.approx(cost * len(calls))
    assert actual["latency_s"] == actual["known_latency_s"] == .25 * len(calls)
    # Only the flagged step cost and aggregate cost may change: this also
    # preserves verdicts, answer, call ordering, tier choice and all latency.
    actual["trace"][index]["cost_usd"] = cost
    actual["cost_usd"] = baseline["cost_usd"]
    assert actual == baseline
    json.dumps(actual, allow_nan=False)


@pytest.mark.parametrize("case", range(len(CASES)))
@pytest.mark.parametrize("factory", [dict, MappingProxyType, NoTruthMapping])
@pytest.mark.parametrize("location", ["flat", "extra", "conflicting_flat", "conflicting_extra"])
def test_mapping_flags_cannot_be_masked_by_other_location(case, factory, location):
    def metadata(i):
        flags = factory({"prior_attempt_usage_unknown": True,
                         "successful_attempt_cost_usd": .02})
        clear = factory({"prior_attempt_usage_unknown": False})
        values = {"cost_usd": .02, "latency_s": .5}
        if location in ("flat", "conflicting_extra"):
            values.update(flags)
            values["extra"] = clear if location == "conflicting_extra" else None
        else:
            values["extra"] = flags
            if location == "conflicting_flat":
                values.update(clear)
        return factory(values)

    result, calls = run_case(case, metadata)
    assert result["cost_usd"] is None
    assert all(step["cost_usd"] is None for step in result["trace"])
    assert result["latency_s"] == .5 * len(calls)
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("case", range(len(CASES)))
@pytest.mark.parametrize("cost", [0, .02])
@pytest.mark.parametrize("extra", [None, {}, [], "unused",
                                  {"usage_missing": False, "prior_attempt_usage_unknown": False}])
def test_known_cost_and_real_zero_remain_known(case, cost, extra):
    result, calls = run_case(case, lambda i: {
        "cost_usd": cost, "latency_s": 0, "extra": extra,
        "usage_missing": False, "prior_attempt_usage_unknown": False,
    })
    assert result["cost_usd"] == pytest.approx(cost * len(calls))
    assert all(step["cost_usd"] == cost for step in result["trace"])
    assert result["latency_s"] == 0
