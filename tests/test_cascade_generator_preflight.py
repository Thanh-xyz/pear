"""Callable configuration preflight, separate from response/error handling; offline."""
import socket

import pytest

from src.routers import cascade


RUNNERS = [cascade.run_self_consistency_cascade, cascade.run_self_verify_cascade]


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network is forbidden in generator preflight tests")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)


@pytest.mark.parametrize("runner", RUNNERS)
@pytest.mark.parametrize("generator", [None, 0, 1, 1.5, "", "generator", object(), False, [], {}])
def test_noncallable_rejected_before_trace_or_dispatch(monkeypatch, runner, generator):
    def forbidden(*args, **kwargs):
        pytest.fail("configuration failure must precede trace construction and result accounting")

    monkeypatch.setattr(cascade, "_step", forbidden)
    monkeypatch.setattr(cascade, "_result", forbidden)
    with pytest.raises(ValueError, match="generate_fn must be callable"):
        runner(generator, "q")


class FalseyGenerator:
    def __init__(self, generate):
        self.generate = generate

    def __bool__(self):
        return False

    def __call__(self, **kwargs):
        return self.generate(**kwargs)


class NoTruthGenerator(FalseyGenerator):
    def __bool__(self):
        raise AssertionError("generator truthiness must not be inspected")


CASES = [
    (cascade.run_self_consistency_cascade, ["42", "42", "7"], ["local"] * 3),
    (cascade.run_self_consistency_cascade, ["1", "2", "3", "42", "42", "7"],
     ["local"] * 3 + ["flash"] * 3),
    (cascade.run_self_consistency_cascade, [str(i) for i in range(1, 10)],
     ["local"] * 3 + ["flash"] * 3 + ["pro"] * 3),
    (cascade.run_self_verify_cascade, ["42", "CÓ"], ["local"] * 2),
    (cascade.run_self_verify_cascade, ["1", "KHÔNG", "42", "CÓ"],
     ["local"] * 2 + ["flash"] * 2),
    (cascade.run_self_verify_cascade, ["1", "KHÔNG", "2", "maybe", "42"],
     ["local"] * 2 + ["flash"] * 2 + ["pro"]),
]


@pytest.mark.parametrize("wrapper", [FalseyGenerator, NoTruthGenerator])
@pytest.mark.parametrize("runner,responses,tiers", CASES)
def test_callable_preserves_exact_result_trace_and_telemetry(wrapper, runner, responses, tiers):
    def run(factory):
        calls = []

        def generate(**kwargs):
            i = len(calls)
            calls.append(kwargs)
            return responses[i], {"latency_s": .5, "cost_usd": .125}

        return runner(factory(generate), " q "), calls

    expected, expected_calls = run(lambda generate: generate)
    actual, calls = run(wrapper)
    assert actual == expected
    assert calls == expected_calls
    assert actual["answer"] == ("9" if len(responses) == 9 else "42")
    assert actual["final_tier"] == tiers[-1]
    assert actual["calls_count"] == len(responses)
    assert actual["tiers_invoked"] == tiers
    assert actual["latency_s"] == actual["known_latency_s"] == .5 * len(responses)
    assert actual["cost_usd"] == .125 * len(responses)
    assert [step["response"] for step in actual["trace"]] == responses


@pytest.mark.parametrize("runner", RUNNERS)
@pytest.mark.parametrize("error_type", [ValueError, TypeError, RuntimeError])
@pytest.mark.parametrize("position", [0, 1])
def test_callable_exceptions_propagate_unchanged(runner, error_type, position):
    error = error_type("failure inside generator")
    calls = []

    def generate(**kwargs):
        calls.append(kwargs)
        if len(calls) == position + 1:
            raise error
        return "42", None

    with pytest.raises(error_type) as caught:
        runner(FalseyGenerator(generate), "q")
    assert caught.value is error
    assert len(calls) == position + 1


@pytest.mark.parametrize("runner", RUNNERS)
def test_callable_response_error_metadata_is_not_configuration_failure(runner):
    """Preserve each runner's existing policy; do not redefine response acceptance."""
    def run(factory):
        calls = []

        def generate(**kwargs):
            calls.append(kwargs)
            # Both an error-bearing response and valid later responses are dispatched.
            response = "CÓ" if "Lời giải đang xét:" in kwargs["prompt"] else "42"
            meta = {"error": "provider failure"} if len(calls) == 1 else None
            return response, meta

        return runner(factory(generate), "q"), calls

    expected, expected_calls = run(lambda generate: generate)
    result, calls = run(FalseyGenerator)
    assert result == expected
    assert calls == expected_calls
    assert len(calls) >= 2
    assert result["calls_count"] == len(calls)
    assert result["latency_s"] is result["cost_usd"] is None
    if runner is cascade.run_self_consistency_cascade:
        assert result["trace"][0]["response_error"] is True
