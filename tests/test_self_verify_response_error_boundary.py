"""AP553: scripted self-verify error boundaries; no provider calls."""
from collections.abc import Mapping

import pytest

from src.routers.cascade import run_self_verify_cascade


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
        raise AssertionError("must not truth-test metadata or error mappings")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP553 must remain offline")
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def run(outputs):
    calls = []

    def generate(**kwargs):
        index = len(calls)
        calls.append(kwargs)
        return outputs[index]

    return run_self_verify_cascade(generate, " q "), calls


@pytest.mark.parametrize("position", range(5))
@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("marker", [True, "timeout", NoTruthMapping({"type": "transport"})])
def test_error_at_every_call_cannot_supply_answer_or_authority(position, nested, marker):
    # Earlier cheap tiers reject normally; the affected cheap tier gets CÓ.
    texts = ["42", "KHÔNG", "7", "KHÔNG", "9"]
    if position < 4:
        texts[position if position % 2 else position + 1] = "CÓ"
    outputs = [(text, {"cost_usd": .125, "latency_s": .5}) for text in texts]
    metadata = dict(outputs[position][1])
    metadata.update({"extra": NoTruthMapping({"error": marker})} if nested
                    else {"error": marker})
    outputs[position] = (texts[position], NoTruthMapping(metadata))
    result, calls = run(outputs)
    assert result["answer"] == (None if position == 4 else "9")
    assert result["final_tier"] == "pro"
    assert result["tiers_invoked"] == ["local", "local", "flash", "flash", "pro"]
    assert result["calls_count"] == len(calls) == 5
    assert result["cost_usd"] == .625
    assert result["latency_s"] == result["known_latency_s"] == 2.5
    assert [step["response"] for step in result["trace"]] == texts
    assert result["trace"][position]["response_error"] is True
    assert all("response_error" not in step for i, step in enumerate(result["trace"])
               if i != position)
    if position in (1, 3):
        assert result["trace"][position]["verdict"] is None
    assert calls[0]["prompt"] == calls[2]["prompt"] == calls[4]["prompt"] == " q "
    assert "42" in calls[1]["prompt"] and "7" in calls[3]["prompt"]


@pytest.mark.parametrize("position", [0, 1])
@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("marker", [None, False, "", NoTruthMapping({}), 0, 1, [], ["x"]])
def test_nonmarkers_preserve_early_acceptance(position, nested, marker):
    meta = {"extra": NoTruthMapping({"error": marker})} if nested else {"error": marker}
    outputs = [("42", None), ("CÓ", {})]
    outputs[position] = (outputs[position][0], NoTruthMapping(meta))
    result, calls = run(outputs)
    assert result["answer"] == "42"
    assert result["final_tier"] == "local"
    assert result["calls_count"] == len(calls) == 2
    assert result["cost_usd"] is result["latency_s"] is None
    assert all("response_error" not in step for step in result["trace"])


@pytest.mark.parametrize("position", range(5))
@pytest.mark.parametrize("flag", ["usage_missing", "prior_attempt_usage_unknown"])
def test_error_calls_keep_unknown_usage_and_observed_latency(position, flag):
    texts = ["42", "KHÔNG", "7", "KHÔNG", "9"]
    outputs = [(text, {"cost_usd": .125, "latency_s": .5}) for text in texts]
    outputs[position] = (texts[position], {
        "cost_usd": 0, "latency_s": .5, "extra": {"error": True, flag: True},
    })
    result, _ = run(outputs)
    assert result["calls_count"] == 5
    assert result["cost_usd"] is result["trace"][position]["cost_usd"] is None
    assert result["latency_s"] == 2.5
    assert result["trace"][position]["response"] == texts[position]
    assert result["answer"] == (None if position == 4 else "9")
