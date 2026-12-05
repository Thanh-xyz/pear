import json

import pytest
import requests

from scripts.run_models import summarize
import src.llm_client as clients


@pytest.fixture
def provider(monkeypatch):
    cfg = {"model": "configured", "price_in": None, "price_out": None,
           "max_output_tokens": 512, "rpm": None}
    monkeypatch.setattr(clients, "tier_cfg", lambda _: cfg)
    monkeypatch.setattr(clients, "models_cfg", lambda: {"generation": {"max_retries": 0}})
    monkeypatch.setenv("OPENAI_COMPATIBLE_API_KEY", "test-token-not-real")
    monkeypatch.setenv("OPENAI_COMPATIBLE_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("OPENAI_COMPATIBLE_MODEL", "test-model")
    return cfg


def mock_response(monkeypatch, data, status=200):
    captured = {}
    response = requests.Response()
    response.status_code = status
    response.url = "https://provider.example/v1/responses"
    response._content = json.dumps(data).encode()
    def post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return response
    monkeypatch.setattr(clients.requests, "post", post)
    return captured


def reply():
    return {"model": "served-model", "status": "completed",
            "output": [{"type": "reasoning", "summary": []},
                       {"type": "message", "content": [{"type": "output_text", "text": "Đáp án: 2"}]}],
            "usage": {"input_tokens": 10, "output_tokens": 30,
                      "output_tokens_details": {"reasoning_tokens": 20}}}


def test_provider_request_and_response_keep_unknown_price(provider, monkeypatch):
    captured = mock_response(monkeypatch, reply())
    result = clients.ResponsesClient("reference").generate("1+1", system="Giải ngắn")
    assert result.error is None
    assert captured["url"] == "https://provider.example/v1/responses"
    assert captured["headers"]["Authorization"] == "Bearer test-token-not-real"
    assert captured["allow_redirects"] is False
    assert captured["json"] == {"model": "test-model", "input": "1+1", "instructions": "Giải ngắn",
                                "store": False, "max_output_tokens": 512}
    assert result.text == "Đáp án: 2"
    assert result.model == "served-model"
    assert (result.input_tokens, result.output_tokens, result.thinking_tokens) == (10, 10, 20)
    assert result.cost_usd is None


def test_reasoning_usage_not_charged_twice(provider, monkeypatch):
    provider.update(price_in=2, price_out=3)
    mock_response(monkeypatch, reply())
    result = clients.ResponsesClient("reference").generate("test")
    assert result.cost_usd == pytest.approx((10*2 + 30*3)/1_000_000)


def test_missing_usage_does_not_become_zero_cost(provider, monkeypatch):
    provider.update(price_in=2, price_out=3)
    mock_response(monkeypatch, {"status": "completed", "output_text": "2"})
    result = clients.ResponsesClient("reference").generate("test")
    assert result.extra["usage_missing"] is True
    assert result.cost_usd is None


def test_missing_key_fails_before_network(provider, monkeypatch):
    monkeypatch.delenv("OPENAI_COMPATIBLE_API_KEY")
    monkeypatch.setattr(clients.requests, "post", lambda *a, **k: pytest.fail("No request expected"))
    result = clients.ResponsesClient("reference").generate("test")
    assert "Thiếu OPENAI_COMPATIBLE_API_KEY" in result.error


@pytest.mark.parametrize("base", ["", "http://provider.example", "https://user:pass@provider.example", "https://provider.example?key=x"])
def test_provider_requires_explicit_safe_https_endpoint(provider, monkeypatch, base):
    monkeypatch.setenv("OPENAI_COMPATIBLE_BASE_URL", base)
    monkeypatch.setattr(clients.requests, "post", lambda *a, **k: pytest.fail("No request expected"))
    assert clients.ResponsesClient("reference").generate("test").error


def test_redirect_is_not_followed(provider, monkeypatch):
    captured = mock_response(monkeypatch, {}, status=302)
    assert "redirect" in clients.ResponsesClient("reference").generate("test").error
    assert captured["allow_redirects"] is False


def test_provider_error_body_not_copied_into_logs(provider, monkeypatch):
    mock_response(monkeypatch, {"status": "failed", "error": {"message": "test-token-not-real"}})
    result = clients.ResponsesClient("reference").generate("test")
    assert result.error
    assert "test-token-not-real" not in result.error


def test_summary_unknown_cost_is_not_printed_as_free(tmp_path, capsys):
    p = tmp_path / "responses.jsonl"
    p.write_text(json.dumps({"id": "one", "source": "source", "error": None, "correct": True,
                             "cost_usd": None, "latency_s": 1.0, "pred": "2"}) + "\n")
    summarize(p)
    assert "unknown" in capsys.readouterr().out


def test_user_supplied_provider_headers_are_read_only_from_explicit_env(provider, monkeypatch):
    provider['headers_env']='TEST_PROVIDER_HEADERS'
    monkeypatch.setenv('TEST_PROVIDER_HEADERS',json.dumps({'x-openai-actor-authorization':'fake-user-supplied-header'}))
    captured=mock_response(monkeypatch,reply())
    assert not clients.ResponsesClient('reference').generate('probe').error
    assert captured['headers']['x-openai-actor-authorization']=='fake-user-supplied-header'
    assert captured['headers']['Authorization']=='Bearer test-token-not-real'


@pytest.mark.parametrize('headers',[{'Authorization':'other'},{'Cookie':'other'},
    {'Host':'other'},{'X-API-Key':'other'},{'x-test':'bad\\nvalue'},['not-an-object']])
def test_provider_headers_cannot_override_security_headers(provider,monkeypatch,headers):
    if isinstance(headers,dict) and headers.get('x-test'):
        headers['x-test']='bad'+chr(10)+'value'
    provider['headers_env']='TEST_PROVIDER_HEADERS'
    monkeypatch.setenv('TEST_PROVIDER_HEADERS',json.dumps(headers))
    monkeypatch.setattr(clients.requests,'post',lambda *a,**kw:pytest.fail('No network'))
    assert clients.ResponsesClient('reference').generate('probe').error
