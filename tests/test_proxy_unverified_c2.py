"""AP142: logical Verify outcomes at the proxy boundary, fully offline."""
import json
from unittest.mock import Mock

from fastapi.testclient import TestClient
import pytest

from proxy.app import create_app
from proxy.pipeline import ProxyPipeline


QUESTION = "12 + 35"
ANALYSIS = '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}'
SECRET = "INTERNAL_TRIAL_SOLUTION_47"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Only fake clients and in-process HTTP are allowed")
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)


def reply(text, **extra):
    return dict(text=text, input_tokens=7, output_tokens=3,
                thinking_tokens=1, cost_usd=0.02, latency_s=0.1, **extra)


def pipeline(config, responses):
    client = Mock()
    client.generate.side_effect = responses
    return ProxyPipeline(pro_chain_config=config, client_factory=lambda _: client), client


@pytest.mark.parametrize("config", ["C2", "C2-mix"])
@pytest.mark.parametrize("verdict,error,loops", [
    (reply('{"hop_le":false}'), "verify_failed", 3),
    (reply("invalid JSON"), "verify_unknown", 1),
    (reply('{"hop_le":"true"}'), "verify_unknown", 1),
    (reply('{"hop_le":true}', error="timeout"), "timeout", 1),
    (RuntimeError("private transport detail"), "verify_transport_RuntimeError", 1),
])
def test_unaccepted_solution_is_error_never_cached(config, verdict, error, loops):
    responses = [reply(ANALYSIS)]
    for _ in range(loops):
        responses += [reply(SECRET), verdict]
    subject, client = pipeline(config, responses * 2)
    for _ in range(2):
        result = subject.answer(QUESTION)
        assert result["cached"] is False
        assert result["error"] == error
        assert SECRET not in result["answer"]
        assert result["answer"].strip()
        assert [s["step"] for s in result["trace"]] == ["analyze"] + ["solve", "verify"] * loops
        assert [s["attempt"] for s in result["trace"][1:]] == [i for i in range(1, loops + 1) for _ in range(2)]
        tiers = [s["tier"] for s in result["trace"]]
        assert tiers == (["pro"] * len(responses) if config == "C2" else ["flash"] + ["pro", "flash"] * loops)
        if isinstance(verdict, Exception):
            assert result["cost_usd"] is None
            assert result["tokens_in"] is result["tokens_out"] is result["thinking_tokens"] is None
        else:
            assert result["cost_usd"] == pytest.approx(0.02 * len(responses))
            assert (result["tokens_in"], result["tokens_out"], result["thinking_tokens"]) == (7 * len(responses), 3 * len(responses), len(responses))
    assert client.generate.call_count == 2 * len(responses)


@pytest.mark.parametrize("config", ["C0", "C1", "C2", "C2-mix"])
def test_accepted_and_direct_answers_remain_cacheable(config):
    responses = [reply(SECRET)] if config in ("C0", "C1") else [reply(ANALYSIS), reply(SECRET), reply('{"hop_le":true}')]
    subject, client = pipeline(config, responses)
    first, second = subject.answer(QUESTION), subject.answer(QUESTION)
    assert first["error"] is second["error"] is None
    assert first["answer"] == second["answer"] == SECRET
    assert not first["cached"] and second["cached"]
    assert client.generate.call_count == len(responses)


@pytest.mark.parametrize("config", ["C2", "C2-mix"])
def test_rejected_then_accepted_answer_only_caches_acceptance(config):
    subject, client = pipeline(config, [reply(ANALYSIS), reply(SECRET), reply("bad JSON"),
                                       reply(ANALYSIS), reply("accepted"), reply('{"hop_le":true}')])
    assert subject.answer(QUESTION)["error"] == "verify_unknown"
    accepted = subject.answer(QUESTION)
    assert accepted["answer"] == "accepted" and not accepted["cached"]
    assert subject.answer(QUESTION)["cached"]
    assert client.generate.call_count == 6


@pytest.mark.parametrize("config", ["C2", "C2-mix"])
def test_missing_usage_on_unaccepted_verify_is_unknown(config):
    subject, client = pipeline(config, [reply(ANALYSIS), reply(SECRET),
                                       reply("bad JSON", extra={"usage_missing": True})])
    result = subject.answer(QUESTION)
    assert result["error"] == "verify_unknown"
    assert result["tokens_in"] is result["tokens_out"] is result["thinking_tokens"] is result["cost_usd"] is None
    assert client.generate.call_count == len(result["trace"]) == 3


@pytest.mark.parametrize("config", ["C2", "C2-mix"])
@pytest.mark.parametrize("failure", ["analyze", "solve"])
def test_early_failure_retains_original_error(config, failure):
    responses = [reply("bad analysis")] if failure == "analyze" else [reply(ANALYSIS), reply(SECRET, error="timeout")]
    subject, client = pipeline(config, responses)
    result = subject.answer(QUESTION)
    assert result["error"] == ("analyze_invalid_json" if failure == "analyze" else "timeout")
    assert SECRET not in result["answer"]
    assert client.generate.call_count == len(result["trace"]) == len(responses)


def test_hint_http_hides_unaccepted_internal_solution():
    subject, client = pipeline("C2-mix", [reply(ANALYSIS), reply(SECRET), reply("bad JSON")])
    with TestClient(create_app(pipeline=subject)) as http:
        response = http.post("/v1/chat/completions", json={
            "mode": "hint", "messages": [{"role": "user", "content": QUESTION}],
        })
    assert response.status_code == 200
    assert SECRET not in response.text
    body = response.json()
    assert "Chưa thể" in body["choices"][0]["message"]["content"]
    assert [s["step"] for s in body["x_router"]["trace"]] == ["analyze", "solve", "verify"]
    assert all("text" not in s and "parsed_json" not in s for s in body["x_router"]["trace"])
    assert client.generate.call_count == 3
