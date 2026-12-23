"""AP346: feedback schema only, scripted clients; no mathematical validation."""
import json
from unittest.mock import Mock

import pytest

from proxy.pipeline import ProxyPipeline
from src.chains.chain import run_chain


CONFIGS = ("C2", "C2-mix", "C3", "C3-mix")
INVALID = ({"message": "fix"}, ["fix"], 42, 1.5, True, None)
ANALYSIS = '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}'
SOLUTION = "INTERNAL_AP346_SOLUTION"
FEEDBACK = '  Sửa \\frac{a}{b}; {question}\nGiữ nguyên dấu và khoảng trắng.  '
FALLBACK = "Lời giải có lỗi tính toán hoặc lập luận, hãy kiểm tra lại."


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP346 permits only injected offline clients")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def reply(text):
    return dict(text=text, input_tokens=7, output_tokens=3,
                thinking_tokens=1, cost_usd=0.02, latency_s=0.1)


def verdict(hop_le, **fields):
    return reply(json.dumps(dict(hop_le=hop_le, **fields), ensure_ascii=False))


def execute(config, responses):
    client = Mock()
    client.generate.side_effect = responses
    result = run_chain("1+1", config=config, max_verify_retries=2,
                       client_factory=lambda _: client)
    assert client.generate.call_count == result.total_calls == len(responses)
    return result, client


@pytest.mark.parametrize("config", CONFIGS)
@pytest.mark.parametrize("hop_le", [True, False])
@pytest.mark.parametrize("loi", INVALID)
def test_present_nonstring_feedback_stops_before_retry_and_tutor(config, hop_le, loi):
    response = verdict(hop_le, loi=loi)
    result, _ = execute(config, [reply(ANALYSIS), reply(SOLUTION), response])
    assert result.verify_passed is None
    assert result.verify_loops == 1 and result.tutor_mode is None
    assert [t.step for t in result.traces] == ["analyze", "solve", "verify"]
    trace = result.traces[-1]
    assert trace.error == "verify_unknown"
    assert trace.text == response["text"]
    assert trace.parsed_json == json.loads(response["text"])
    assert (trace.input_tokens, trace.output_tokens, trace.thinking_tokens) == (7, 3, 1)
    assert trace.cost_usd == 0.02
    assert (result.input_tokens, result.output_tokens, result.thinking_tokens) == (21, 9, 3)
    assert result.cost_usd == pytest.approx(0.06)
    assert result.latency_s == pytest.approx(0.3)


@pytest.mark.parametrize("config", CONFIGS)
@pytest.mark.parametrize("hop_le", [True, False])
@pytest.mark.parametrize("fields", [{"loi": FEEDBACK}, {"loi": ""}, {}],
                         ids=["literal-string", "empty-string", "absent"])
def test_string_empty_and_absent_feedback_preserve_behavior(config, hop_le, fields):
    responses = [reply(ANALYSIS), reply(SOLUTION), verdict(hop_le, **fields)]
    if not hop_le:
        responses += [reply("corrected"), verdict(True)]
    if config.startswith("C3"):
        responses += [reply("tutor")]
    result, client = execute(config, responses)
    assert result.verify_passed is True
    assert all(t.error is None for t in result.traces)
    assert result.verify_loops == (1 if hop_le else 2)
    if not hop_le:
        prompt = client.generate.call_args_list[3].args[0]
        expected = fields.get("loi") or FALLBACK
        assert f"\nLưu ý sửa lỗi từ lần kiểm tra trước:\n{expected}\n" in prompt
    if config.startswith("C3"):
        assert result.traces[-1].step == "tutor" and result.final_text == "tutor"
    else:
        assert result.final_text == (SOLUTION if hop_le else "corrected")


@pytest.mark.parametrize("config", CONFIGS)
def test_invalid_feedback_on_later_verify_does_not_reuse_prior_feedback(config):
    responses = [reply(ANALYSIS), reply(SOLUTION), verdict(False, loi=FEEDBACK),
                 reply("second attempt"), verdict(False, loi={"bad": "feedback"})]
    result, _ = execute(config, responses)
    assert result.verify_passed is None and result.verify_loops == 2
    assert result.traces[-1].error == "verify_unknown"
    assert [t.step for t in result.traces] == ["analyze", "solve", "verify", "solve", "verify"]


@pytest.mark.parametrize("config", CONFIGS)
def test_unknown_verify_telemetry_stays_unknown(config):
    response = dict(text=json.dumps({"hop_le": True, "loi": None}))
    result, _ = execute(config, [reply(ANALYSIS), reply(SOLUTION), response])
    assert result.verify_passed is None
    assert result.input_tokens is result.output_tokens is result.thinking_tokens is None
    assert result.cost_usd is result.latency_s is None
    assert result.traces[-1].cost_usd is None


@pytest.mark.parametrize("config", ["C2", "C2-mix"])
@pytest.mark.parametrize("hop_le", [True, False])
@pytest.mark.parametrize("loi", INVALID)
def test_proxy_does_not_cache_rejected_feedback(config, hop_le, loi):
    responses = [reply(ANALYSIS), reply(SOLUTION), verdict(hop_le, loi=loi)]
    client = Mock()
    client.generate.side_effect = responses * 2
    subject = ProxyPipeline(pro_chain_config=config, client_factory=lambda _: client)
    for _ in range(2):
        result = subject.answer("1+1")
        assert result["cached"] is False
        assert result["error"] == "verify_unknown"
        assert SOLUTION not in result["answer"]
        assert [t["step"] for t in result["trace"]] == ["analyze", "solve", "verify"]
        assert result["cost_usd"] == pytest.approx(0.06)
        assert (result["tokens_in"], result["tokens_out"], result["thinking_tokens"]) == (21, 9, 3)
    assert client.generate.call_count == 6
