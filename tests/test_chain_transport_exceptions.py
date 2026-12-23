"""AP184: offline exceptions at both client boundaries, including repairs."""
import json
from unittest.mock import Mock

import pytest

from src.chains.chain import run_chain


PRIVATE = "synthetic-private-exception-body"
PLAN = json.dumps(dict(dang_bai="sum", kien_thuc=["addition"], ke_hoach=["add"]))


def reply(text):
    return dict(text=text, input_tokens=7, output_tokens=3, thinking_tokens=1,
                cost_usd=0.02, latency_s=0.5)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Only injected clients; network forbidden")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def failing_factory(prefix, boundary, exception):
    client = Mock()
    client.generate.side_effect = prefix + [exception]
    factory = Mock(return_value=client)
    if boundary == "factory":
        factory.side_effect = [client] * len(prefix) + [exception]
    return factory, client


@pytest.mark.parametrize("config", ["C2", "C2-mix", "C3", "C3-mix"])
@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("boundary", ["factory", "generate"])
@pytest.mark.parametrize("step,attempt", [
    ("analyze", 1), ("solve", 1), ("verify", 1),
    ("solve", 2), ("verify", 2), ("tutor", 1),
])
def test_transport_exception_retains_trace_and_next_invocation_is_clean(
    config, mode, boundary, step, attempt,
):
    if step == "tutor" and not config.startswith("C3"):
        pytest.skip("C2 does not invoke Tutor")
    prefix = [] if step == "analyze" else [reply(PLAN)]
    if attempt == 2:
        prefix += [reply("old solution"), reply('{"hop_le":false,"loi":"repair"}')]
    if step in ("verify", "tutor"):
        prefix.append(reply("internal solution"))
    if step == "tutor":
        prefix.append(reply('{"hop_le":true}'))
    factory, client = failing_factory(prefix, boundary, RuntimeError(PRIVATE))
    result = run_chain("1+1", config=config, tutor_mode=mode,
                       client_factory=factory, max_verify_retries=2)
    assert factory.call_count == result.total_calls == len(prefix) + 1
    assert client.generate.call_count == len(prefix) + (boundary == "generate")
    trace = result.traces[-1]
    assert (trace.step, trace.attempt, trace.text, trace.parsed_json) == (step, attempt, "", None)
    assert trace.error == f"{step}_transport_RuntimeError"
    for index, prior in enumerate(result.traces[:-1]):
        assert prior.text == prefix[index]["text"]
        assert prior.input_tokens == 7 and prior.output_tokens == 3
        assert prior.thinking_tokens == 1
        assert prior.cost_usd == 0.02 and prior.latency_s == 0.5
    for field in ("input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "latency_s"):
        assert getattr(trace, field) is None
        assert getattr(result, field) is None
    assert PRIVATE not in json.dumps(result.to_dict())
    assert result.tutor_mode is None
    assert result.verify_passed is (True if step == "tutor" else None)
    assert result.verify_loops == (attempt - 1) + (step in ("verify", "tutor"))
    if step in ("analyze", "solve", "tutor"):
        assert result.final_text is None
    if step in ("analyze", "solve"):
        assert result.solved_text is None
    if step == "tutor":
        assert result.solved_text == "internal solution"
    expected_tier = "flash" if config.endswith("-mix") and step in ("analyze", "verify") else "pro"
    assert trace.tier == expected_tier
    # Reuse the same injected factory, clearing only its scripted transport fault.
    factory.side_effect = None
    client.generate.side_effect = [reply(PLAN), reply("fresh solution"), reply('{"hop_le":true}')]
    if config.startswith("C3"):
        client.generate.side_effect = [reply(PLAN), reply("fresh solution"),
                                       reply('{"hop_le":true}'), reply("fresh tutor")]
    fresh = run_chain("1+1", config=config, tutor_mode=mode, client_factory=factory)
    assert fresh.verify_passed is True
    assert all(t.error is None and t.attempt == 1 for t in fresh.traces)
    assert fresh.total_calls == (4 if config.startswith("C3") else 3)
    assert fresh.cost_usd == pytest.approx(fresh.total_calls * 0.02)
    assert fresh.final_text == ("fresh tutor" if config.startswith("C3") else "fresh solution")


@pytest.mark.parametrize("config", ["C0", "C1"])
@pytest.mark.parametrize("boundary", ["factory", "generate"])
def test_direct_configs_keep_existing_runner_exception_contract(config, boundary):
    factory, _ = failing_factory([], boundary, RuntimeError(PRIVATE))
    with pytest.raises(RuntimeError):
        run_chain("1+1", config=config, client_factory=factory)


@pytest.mark.parametrize("exception_type", [KeyboardInterrupt, SystemExit])
@pytest.mark.parametrize("boundary", ["factory", "generate"])
@pytest.mark.parametrize("step", ["analyze", "solve", "verify", "tutor"])
def test_process_control_exceptions_are_not_swallowed(exception_type, boundary, step):
    count = {"analyze": 0, "solve": 1, "verify": 2, "tutor": 3}[step]
    prefix = [reply(PLAN), reply("solution"), reply('{"hop_le":true}')][:count]
    factory, _ = failing_factory(prefix, boundary, exception_type(PRIVATE))
    with pytest.raises(exception_type):
        run_chain("1+1", config="C3", client_factory=factory)
