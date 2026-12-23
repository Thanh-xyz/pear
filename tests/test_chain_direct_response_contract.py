"""AP386: direct answers validate content without changing transport policy."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts.run_chains import run_chains_batch
from src.chains.chain import run_chain


INVALID = [None, {}, {"answer": 2}, [], ["2"], 0, 42, 1.5, False, True, "", " \t\n"]
MATH = "  Ta có $x=\\frac{1}{2}$.\nĐáp án: \\(\\frac{1}{2}\\)\n"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Only injected clients; network forbidden")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def response(text, **kwargs):
    return dict(text=text, input_tokens=7, output_tokens=3, thinking_tokens=1,
                cost_usd=0.02, latency_s=0.5, **kwargs)


def factory_for(reply):
    return Mock(return_value=Mock(generate=Mock(return_value=reply)))


def assert_telemetry(result):
    for name, expected in dict(input_tokens=7, output_tokens=3, thinking_tokens=1,
                               cost_usd=0.02, latency_s=0.5).items():
        assert getattr(result, name) == expected
        assert getattr(result.traces[0], name) == expected
    assert result.total_calls == 1
    assert result.verify_loops == 0
    assert result.verify_passed is result.tutor_mode is None


@pytest.mark.parametrize("config,step", [("C0", "solve_zero_shot"), ("C1", "solve_cot")])
@pytest.mark.parametrize("text", INVALID)
@pytest.mark.parametrize("envelope", [dict, SimpleNamespace])
def test_invalid_content_is_never_a_solution(config, step, text, envelope):
    factory = factory_for(envelope(**response(text)))
    result = run_chain("1+1", config=config, client_factory=factory)
    assert result.final_text is result.solved_text is None
    trace, = result.traces
    assert trace.error == f"{step}_invalid_text"
    assert trace.text == (text if isinstance(text, str) else "")
    assert trace.parsed_json is None
    assert trace.step == step and trace.attempt == 1 and trace.tier == "pro"
    assert_telemetry(result)
    factory.assert_called_once_with("pro")
    factory.return_value.generate.assert_called_once()


@pytest.mark.parametrize("config", ["C0", "C1"])
@pytest.mark.parametrize("text", [MATH, None, {"answer": 2}])
def test_response_error_wins_and_keeps_trace(config, text):
    result = run_chain("1+1", config=config,
                       client_factory=factory_for(response(text, error="timeout")))
    assert result.final_text is result.solved_text is None
    assert result.traces[0].error == "timeout"
    assert result.traces[0].text == (text if isinstance(text, str) else "")
    assert_telemetry(result)


@pytest.mark.parametrize("config", ["C0", "C1"])
@pytest.mark.parametrize("error", [None, ""])
@pytest.mark.parametrize("envelope", [dict, SimpleNamespace])
def test_valid_math_and_accounting_are_unchanged(config, error, envelope):
    result = run_chain("1+1", config=config,
                       client_factory=factory_for(envelope(**response(MATH, error=error))))
    assert result.final_text == result.solved_text == result.traces[0].text == MATH
    assert not result.traces[0].error
    assert_telemetry(result)


@pytest.mark.parametrize("config", ["C0", "C1"])
@pytest.mark.parametrize("reply", [response(text) for text in INVALID] + [response(MATH, error="timeout")])
def test_runner_never_grades_invalid_response_and_checkpoint_is_terminal(tmp_path, config, reply):
    path = tmp_path / "records.jsonl"
    factory = factory_for(reply)
    grader = Mock(return_value=True)
    options = dict(configs=[config], output_jsonl=path, client_factory=factory, grader=grader)
    rows = [dict(id="001", question="1+1", answer="2", split="val", label=2)]
    records = run_chains_batch(rows, **options)
    record, = records
    assert record["error"] == "step_error"
    assert record["correct"] is record["final_text"] is record["solved_text"] is None
    assert record["total_calls"] == 1 and record["cost_usd"] == 0.02
    assert run_chains_batch(rows, **options) == records
    assert json.loads(path.read_text(encoding="utf-8")) == record
    grader.assert_not_called()
    factory.assert_called_once_with("pro")
    factory.return_value.generate.assert_called_once()
