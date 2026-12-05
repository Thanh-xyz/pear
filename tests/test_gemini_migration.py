"""Opt-in migration isolation and real SDK serialization; no provider inference."""
from copy import copy
from types import SimpleNamespace

import pytest

import src.config as config
import src.llm_client as clients
from scripts.run_models import generation_fingerprint
from src.run_limits import RunLimits


PROFILE = "configs/models.gemini3-candidate.yaml"


def test_opt_in_profile_preserves_default_and_isolates_cached_clients(monkeypatch):
    monkeypatch.delenv("NLP_MODELS_CONFIG", raising=False)
    default = clients.get_client("flash")
    assert default.model == "openai/gpt-oss-20b"
    monkeypatch.setenv("NLP_MODELS_CONFIG", PROFILE)
    candidate = clients.get_client("flash")
    assert candidate.model == "gemini-3.5-flash-lite"
    assert candidate is not default
    assert candidate is clients.get_client("flash")
    monkeypatch.delenv("NLP_MODELS_CONFIG")
    assert clients.get_client("flash") is default


def test_missing_profile_fails_instead_of_silently_falling_back(monkeypatch, tmp_path):
    monkeypatch.setenv("NLP_MODELS_CONFIG", str(tmp_path / "absent.yaml"))
    with pytest.raises(FileNotFoundError):
        config.models_cfg()


def test_absolute_profile_path_matches_project_relative_path(monkeypatch):
    monkeypatch.setenv("NLP_MODELS_CONFIG", PROFILE)
    relative = config.models_cfg()
    monkeypatch.setenv("NLP_MODELS_CONFIG", str(config.ROOT / PROFILE))
    assert config.models_cfg() is relative


@pytest.mark.parametrize("tier,level", [("flash", "minimal"), ("pro", "medium")])
def test_sdk_payload_uses_new_thinking_and_omits_temperature(monkeypatch, tier, level):
    monkeypatch.setenv("NLP_MODELS_CONFIG", PROFILE)
    client = clients.GeminiClient(tier)
    captured = {}
    def generate(**kw):
        captured.update(kw)
        return SimpleNamespace(text="Đáp án: 39", usage_metadata=SimpleNamespace(
            prompt_token_count=128, candidates_token_count=10, thoughts_token_count=5),
            candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name="STOP"))],
            model_version=client.model)
    monkeypatch.setattr(clients.GeminiClient, "sdk", lambda self: SimpleNamespace(
        models=SimpleNamespace(generate_content=generate)))
    response = client.generate("probe", system="system", max_retries=0)
    payload = captured["config"].model_dump(exclude_none=True, by_alias=True)
    assert "temperature" not in payload
    assert payload["thinkingConfig"] == {"thinkingLevel": level.upper()}
    assert captured["model"] == client.model
    assert response.error is None
    assert response.cost_usd == pytest.approx(client.cost(128, 10, 5))


@pytest.mark.parametrize("tier,options", [
    ("pro", {"thinking_level": "minimal"}),
    ("pro", {"thinking_budget": 2048}),
    ("flash", {"thinking_level": "none"}),
    ("flash", {"thinking_budget": 0, "thinking_level": None}),
])
def test_bad_effective_thinking_fails_before_count_or_generate(monkeypatch, tier, options):
    monkeypatch.setenv("NLP_MODELS_CONFIG", PROFILE)
    monkeypatch.setattr(clients.GeminiClient, "sdk", lambda: pytest.fail("No network"))
    budget = RunLimits(max_requests=2, max_seconds=10, max_output_tokens=8192, max_cost_usd=1)
    response = clients.GeminiClient(tier).generate("probe", limits=budget, **options)
    assert response.error
    assert response.extra["attempts"] == 0
    assert budget.snapshot()["requests"] == 0


def test_profile_generation_contract_changes_with_model_thinking_and_sampling(monkeypatch):
    monkeypatch.setenv("NLP_MODELS_CONFIG", PROFILE)
    client = copy(clients.get_client("pro")); client.cfg = dict(client.cfg)
    fingerprint = generation_fingerprint(client, {})
    for change in [{"thinking_level": "low"}, {"supports_temperature": True}]:
        other = copy(client); other.cfg = client.cfg | change
        assert generation_fingerprint(other, {}) != fingerprint
    other = copy(client); other.model = "gemini-3.1-pro-preview"
    assert generation_fingerprint(other, {}) != fingerprint


def test_default_config_still_blocks_old_alias_before_network(monkeypatch):
    monkeypatch.setenv("NLP_MODELS_CONFIG", "configs/models.gemini25-legacy.yaml")
    monkeypatch.setattr(clients.GeminiClient, "sdk", lambda: pytest.fail("No network"))
    response = clients.GeminiClient("pro").generate("probe", max_retries=0)
    assert response.extra["attempts"] == 0
    assert "2026-12-01" in response.error


@pytest.mark.parametrize("system", [None, "Hướng dẫn hệ thống"])
def test_count_tokens_rest_includes_exact_system_and_prompt(monkeypatch, system):
    monkeypatch.setenv("NLP_MODELS_CONFIG", PROFILE)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    captured = {}
    def post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return SimpleNamespace(status_code=200, raise_for_status=lambda: None,
                               json=lambda: {"totalTokens": 128})
    monkeypatch.setattr(clients.requests, "post", post)
    assert clients.GeminiClient("pro")._count_input_tokens("đề toán", system, 13) == 128
    assert captured["url"].endswith("/models/gemini-3.8-flash:countTokens")
    assert "fake-test-key" not in captured["url"]
    assert captured["headers"] == {"x-goog-api-key": "fake-test-key"}
    assert captured["allow_redirects"] is False and captured["timeout"] == 13
    body = captured["json"]
    assert set(body) == {"generateContentRequest"}
    request = body["generateContentRequest"]
    assert request["model"] == "models/gemini-3.8-flash"
    assert request["contents"] == [{"role": "user", "parts": [{"text": "đề toán"}]}]
    assert request.get("systemInstruction") == ({"parts": [{"text": system}]} if system else None)


@pytest.mark.parametrize("bad_count", [None, True, -1, "128"])
def test_invalid_count_fails_closed_before_generation(monkeypatch, bad_count):
    monkeypatch.setenv("NLP_MODELS_CONFIG", PROFILE)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setattr(clients.requests, "post", lambda *a, **kw: SimpleNamespace(
        status_code=200, raise_for_status=lambda: None, json=lambda: {"totalTokens": bad_count}))
    monkeypatch.setattr(clients.GeminiClient, "sdk", lambda: pytest.fail("No generation"))
    budget = RunLimits(max_requests=2, max_seconds=10, max_output_tokens=8192, max_cost_usd=1)
    response = clients.GeminiClient("pro").generate("probe", limits=budget)
    assert response.extra["attempts"] == 0
    assert "Invalid native" in response.error
    assert budget.snapshot()["requests"] == 1


def test_count_redirect_is_not_followed(monkeypatch):
    monkeypatch.setenv("NLP_MODELS_CONFIG", PROFILE)
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setattr(clients.requests, "post", lambda *a, **kw: SimpleNamespace(status_code=307))
    with pytest.raises(RuntimeError, match="redirect"):
        clients.GeminiClient("pro")._count_input_tokens("probe", None, 10)
