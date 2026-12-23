"""AP057: injected transport/response failures, never live inference."""
import json
from unittest.mock import Mock

import pytest

from src.chains.chain import run_chain
from src.llm_client import LLMResponse


CONFIGS = ("C2", "C2-mix", "C3", "C3-mix")
ANALYSIS = json.dumps(dict(dang_bai="cộng", kien_thuc=["cộng"], ke_hoach=["tính"]))
SECRET = "private-exception-body-do-not-expose"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Only injected fake clients are allowed")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def reply(text, **extra):
    return {"text": text, "input_tokens": 7, "output_tokens": 3,
            "thinking_tokens": 1, "cost_usd": 0.02, "latency_s": 0.5, **extra}


def execute(config, responses, **kwargs):
    client = Mock()
    client.generate.side_effect = responses
    result = run_chain("1+1", config=config, client_factory=Mock(return_value=client), **kwargs)
    assert result.total_calls == client.generate.call_count == len(responses)
    return result, client


@pytest.mark.parametrize("config", CONFIGS)
@pytest.mark.parametrize("verdict", [True, False])
def test_verify_error_cannot_authorize_tutor_or_retry(config, verdict):
    result, _ = execute(config, [reply(ANALYSIS), reply("Đáp án: 2"),
                                reply(json.dumps({"hop_le": verdict}), error="timeout")])
    assert result.verify_passed is None
    assert result.verify_loops == 1
    assert result.tutor_mode is None
    assert result.traces[-1].error == "timeout"
    assert result.traces[-1].parsed_json is None
    assert result.traces[-1].text == json.dumps({"hop_le": verdict})
    assert result.cost_usd == pytest.approx(0.06)
    assert result.input_tokens == 21 and result.output_tokens == 9
    assert result.thinking_tokens == 3 and result.latency_s == 1.5


@pytest.mark.parametrize("config", CONFIGS)
@pytest.mark.parametrize("text", [None, "", " \n", 42, True, {"answer": 2}, ["2"]])
def test_invalid_solve_does_not_reach_verify(config, text):
    result, _ = execute(config, [reply(ANALYSIS), reply(text)])
    assert result.final_text is result.solved_text is result.verify_passed is None
    assert result.verify_loops == 0
    assert result.traces[-1].error == "solve_invalid_text"
    assert result.cost_usd == pytest.approx(0.04)


@pytest.mark.parametrize("config", CONFIGS)
def test_solve_response_error_does_not_reach_verify(config):
    result, _ = execute(config, [reply(ANALYSIS), reply("plausible solution", error="timeout")])
    assert result.final_text is result.solved_text is result.verify_passed is None
    assert result.traces[-1].text == "plausible solution"
    assert result.traces[-1].error == "timeout"


@pytest.mark.parametrize("config", CONFIGS)
@pytest.mark.parametrize("step", ["solve", "verify", "tutor"])
def test_transport_exception_is_safe_and_preserves_prior_telemetry(config, step):
    if step == "tutor" and not config.startswith("C3"):
        pytest.skip("C2 has no Tutor")
    responses = [reply(ANALYSIS)]
    if step != "solve":
        responses.append(reply("Đáp án: 2"))
    if step == "tutor":
        responses.append(reply('{"hop_le":true}'))
    responses.append(RuntimeError(SECRET))
    result, _ = execute(config, responses)
    assert SECRET not in json.dumps(result.to_dict())
    assert result.traces[-1].error == f"{step}_transport_RuntimeError"
    assert result.traces[-1].text == ""
    assert result.cost_usd is result.input_tokens is result.output_tokens is None
    assert result.thinking_tokens is result.latency_s is None
    assert all(t.cost_usd == 0.02 for t in result.traces[:-1])
    assert result.traces[-1].cost_usd is None
    assert result.verify_passed is (True if step == "tutor" else None)
    assert result.tutor_mode is None
    if step == "tutor":
        assert result.final_text is None
        assert result.solved_text == "Đáp án: 2"


@pytest.mark.parametrize("step", ["solve", "verify", "tutor"])
def test_client_factory_failure_is_traced(step):
    client = Mock()
    client.generate.side_effect = [reply(ANALYSIS), reply("Đáp án: 2"), reply('{"hop_le":true}')]
    count = {"solve": 1, "verify": 2, "tutor": 3}[step]
    factory = Mock(side_effect=[client] * count + [ValueError(SECRET)])
    result = run_chain("1+1", config="C3", client_factory=factory)
    assert result.total_calls == count + 1
    assert client.generate.call_count == count
    assert result.traces[-1].error == f"{step}_transport_ValueError"
    assert SECRET not in json.dumps(result.to_dict())
    assert result.cost_usd is None


@pytest.mark.parametrize("text", [None, "", " \n", 42, True, {}, []])
@pytest.mark.parametrize("step", ["verify", "tutor"])
def test_invalid_later_response_is_not_published(text, step):
    responses = [reply(ANALYSIS), reply("Đáp án: 2")]
    if step == "tutor":
        responses.append(reply('{"hop_le":true}'))
    responses.append(reply(text))
    result, _ = execute("C3", responses)
    assert result.traces[-1].error == f"{step}_invalid_text"
    assert result.tutor_mode is None
    assert result.verify_passed is (True if step == "tutor" else None)
    if step == "tutor":
        assert result.final_text is None


def test_tutor_response_error_preserves_usage_but_not_answer():
    result, _ = execute("C3", [reply(ANALYSIS), reply("Đáp án: 2"),
                               reply('{"hop_le":true}'), reply("untrusted tutor", error="timeout")])
    assert result.final_text is result.tutor_mode is None
    assert result.verify_passed is True
    assert result.solved_text == "Đáp án: 2"
    assert result.traces[-1].text == "untrusted tutor"
    assert result.cost_usd == pytest.approx(0.08)


@pytest.mark.parametrize("step", ["solve", "verify"])
def test_failure_on_retry_does_not_reuse_previous_solution(step):
    responses = [reply(ANALYSIS), reply("old solution"), reply('{"hop_le":false,"loi":"fix this"}')]
    if step == "verify":
        responses.append(reply("new solution"))
    responses.append(reply("untrusted", error="timeout"))
    result, client = execute("C3", responses)
    assert result.verify_passed is None
    assert result.tutor_mode is None
    assert "fix this" in client.generate.call_args_list[3].args[0]
    assert result.traces[-1].attempt == 2
    assert result.verify_loops == (1 if step == "solve" else 2)
    if step == "solve":
        assert result.final_text is result.solved_text is None


@pytest.mark.parametrize("step", ["solve", "verify", "tutor"])
@pytest.mark.parametrize("cost", [None, 0.0, 0.12])
def test_llm_response_missing_usage_does_not_report_default_zero_tokens(step, cost):
    responses = [reply(ANALYSIS)]
    if step != "solve":
        responses.append(reply("Đáp án: 2"))
    if step == "tutor":
        responses.append(reply('{"hop_le":true}'))
    responses.append(LLMResponse(
        tier="pro", model="offline-fake", error="failed",
        text='{"hop_le":true}' if step == "verify" else "untrusted content",
        cost_usd=cost, latency_s=1.25, extra={"usage_missing": True},
    ))
    result, _ = execute("C3", responses)
    failed = result.traces[-1]
    assert failed.step == step and failed.error == "failed"
    assert failed.input_tokens is failed.output_tokens is failed.thinking_tokens is None
    assert result.input_tokens is result.output_tokens is result.thinking_tokens is None
    # AP393: usage_missing overrides even an explicit cost, since it cannot
    # establish the complete spend. Known latency and prior traces survive.
    assert failed.cost_usd is None
    assert failed.latency_s == 1.25
    assert result.latency_s == 0.5 * (len(responses) - 1) + 1.25
    assert result.cost_usd is None
    for trace in result.traces[:-1]:
        assert (trace.input_tokens, trace.output_tokens, trace.thinking_tokens) == (7, 3, 1)
        assert trace.cost_usd == 0.02 and trace.latency_s == 0.5
    assert result.tutor_mode is None
    assert result.verify_passed is (True if step == "tutor" else None)
    assert failed.parsed_json is None
    if step == "solve":
        assert result.verify_loops == 0
        assert result.final_text is result.solved_text is None
    elif step == "verify":
        assert result.verify_loops == 1
        assert [t.step for t in result.traces] == ["analyze", "solve", "verify"]
    else:
        assert result.final_text is None
        assert result.solved_text == "Đáp án: 2"
