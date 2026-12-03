from concurrent.futures import ThreadPoolExecutor
import json
from types import SimpleNamespace

import pytest

import src.llm_client as clients
import src.run_limits as budgets
from src.run_limits import RunLimits, RunLimitExceeded


def limit(**kw):
    return RunLimits(**(dict(max_requests=4, max_seconds=60,
                            max_output_tokens=400, max_cost_usd=1.0) | kw))


@pytest.mark.parametrize("kw", [dict(max_requests=0), dict(max_requests=True),
    dict(max_output_tokens=-1), dict(max_seconds=float("nan")),
    dict(max_seconds=float("inf")), dict(max_cost_usd=-1), dict(max_cost_usd=float("nan"))])
def test_invalid_caps_fail_before_requests(kw):
    with pytest.raises(ValueError):
        limit(**kw)


@pytest.mark.parametrize("change,reason", [
    (dict(max_requests=1), "request_limit"),
    (dict(max_output_tokens=100), "output_token_limit"),
    (dict(max_cost_usd=.5), "cost_limit")])
def test_reservations_stop_before_next_attempt(change, reason):
    budget = limit(**change)
    budget.reserve(output_tokens=100, cost_usd=.5)
    with pytest.raises(RunLimitExceeded, match=reason):
        budget.reserve(output_tokens=100, cost_usd=.5)
    assert budget.snapshot()["requests"] == 1


def test_failed_attempt_keeps_reserve_and_usage_unknown():
    budget = limit(max_cost_usd=.5)
    budget.reserve(output_tokens=100, cost_usd=.5)
    budget.record(None, reserved_cost_usd=.5)
    assert budget.snapshot()["cost_usd"] is None
    assert budget.snapshot()["cost_reserved_usd"] == .5
    with pytest.raises(RunLimitExceeded, match="cost_limit"):
        budget.reserve(output_tokens=100, cost_usd=.1)


def test_atomic_admission_with_concurrent_callers():
    budget = limit(max_requests=4, max_cost_usd=1)
    def reserve(_):
        try:
            budget.reserve(output_tokens=100, cost_usd=.25)
            return True
        except RunLimitExceeded:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(reserve, range(40))) == 4
    assert budget.snapshot()["requests"] == 4


class Clock:
    def __init__(self): self.now = 0.0
    def read(self): return self.now
    def sleep(self, seconds): self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(budgets.time, "monotonic", clock.read)
    monkeypatch.setattr(clients.time, "perf_counter", clock.read)
    monkeypatch.setattr(clients.time, "sleep", clock.sleep)
    monkeypatch.setattr(clients.random, "random", lambda: 0)
    return clock


class FakeLocal(clients.BaseClient):
    provider = "ollama"
    def __init__(self):
        self.tier, self.model = "local", "fake-local"
        self.cfg = {"price_in": 0.0, "price_out": 0.0}
        self.max_retries, self.max_output_tokens, self.timeout = 2, 100, 10
        self.temperature = 0
        self.limiter = clients.RateLimiter(None)
        self.calls = 0

    def _call(self, prompt, system, **kw):
        self.calls += 1
        return clients.LLMResponse(tier=self.tier, model=self.model, text="Đáp án: 2",
                                   input_tokens=5, output_tokens=5)


def test_latency_includes_rate_wait_backoff_failed_and_successful_attempts(clock):
    client = FakeLocal()
    class Limiter:
        def wait(self, max_wait_s=None): clock.sleep(2)
    client.limiter = Limiter()
    def call(prompt, system, **kw):
        client.calls += 1
        clock.sleep(3)
        if client.calls == 1:
            raise ConnectionError("temporary")
        return clients.LLMResponse(tier="local", model="fake", input_tokens=5, output_tokens=5)
    client._call = call
    budget = limit()
    result = client.generate("1+1", limits=budget)
    assert result.error is None
    assert result.latency_s == 11  # 2 + 3 + 1 + 2 + 3
    assert result.extra["attempt_latency_s"] == 3
    assert result.extra["attempts"] == 2
    assert result.cost_usd is None
    assert result.extra["successful_attempt_cost_usd"] == 0
    assert result.extra["prior_attempt_usage_unknown"] is True
    assert budget.snapshot()["requests"] == 2
    assert budget.snapshot()["cost_usd"] is None  # failed attempt cannot be priced as zero


def test_backoff_cannot_cross_deadline(clock):
    client = FakeLocal()
    def call(*a, **kw):
        client.calls += 1; clock.sleep(3)
        raise ConnectionError()
    client._call = call
    result = client.generate("1+1", limits=limit(max_seconds=4))
    assert client.calls == 1
    assert "deadline" in result.error
    assert result.extra["attempts"] == 1
    assert result.latency_s == 3


def test_deadline_rejects_without_request(clock):
    budget = limit(max_seconds=1)
    clock.sleep(1)
    result = FakeLocal().generate("1+1", limits=budget)
    assert "deadline" in result.error
    assert result.extra["attempts"] == 0
    assert result.latency_s == 0
    assert budget.snapshot()["requests"] == 0


def test_native_count_and_generation_each_consume_request_slot():
    client = FakeLocal(); client.provider = "paid"
    client.cfg = {"price_in": 1.0, "price_out": 2.0}
    client._count_input_tokens = lambda *args: 10
    budget = limit(max_requests=2, max_cost_usd=.00021)
    result = client.generate("1+1", limits=budget)
    assert result.error is None
    assert budget.snapshot()["requests"] == 2
    assert budget.snapshot()["cost_reserved_usd"] == pytest.approx(.00021)
    assert client.calls == 1


def test_insufficient_request_slots_after_count_prevents_generation():
    client = FakeLocal(); client.provider = "paid"
    client._count_input_tokens = lambda *args: 10
    result = client.generate("1+1", limits=limit(max_requests=1))
    assert "request_limit" in result.error
    assert result.extra["attempts"] == 0
    assert client.calls == 0


def test_unknown_price_fails_before_any_network_count():
    client = FakeLocal(); client.provider = "paid"; client.cfg["price_in"] = None
    client._count_input_tokens = lambda *args: pytest.fail("No token-count request expected")
    result = client.generate("1+1", limits=limit())
    assert "Unknown price" in result.error
    assert client.calls == 0


def test_unknown_provider_usage_keeps_reservation():
    client = FakeLocal()
    client._call = lambda *a, **kw: clients.LLMResponse(
        tier="local", model="fake", extra={"usage_missing": True})
    budget = limit()
    assert client.generate("1+1", limits=budget).cost_usd is None
    assert budget.snapshot()["output_tokens_reserved"] == 100
    assert budget.snapshot()["cost_usd"] is None


def test_provider_exceeding_reserved_output_stops_followup():
    client = FakeLocal()
    client._call = lambda *a, **kw: clients.LLMResponse(tier="local", model="fake", output_tokens=101)
    budget = limit()
    client.generate("1+1", limits=budget)
    assert budget.snapshot()["stop_reason"] == "provider_exceeded_output_cap"
    assert "provider_exceeded_output_cap" in client.generate("1+1", limits=budget).error


@pytest.mark.parametrize("model", ["gemini-2.5-pro", "gemini-2.5-flash", "models/gemini-2.5-pro"])
def test_redirected_model_alias_blocked_before_network(monkeypatch, model):
    monkeypatch.setattr(clients, "tier_cfg", lambda tier: {"model": model, "rpm": None})
    monkeypatch.setattr(clients, "models_cfg", lambda: {"generation": {"max_retries": 0}})
    monkeypatch.setattr(clients.GeminiClient, "sdk", lambda: pytest.fail("No SDK/network request"))
    result = clients.GeminiClient("pro").generate("1+1", limits=limit())
    assert "2026-12-01" in result.error
    assert result.extra["attempts"] == 0


def test_sdk_internal_retry_is_disabled(monkeypatch):
    from google import genai
    captured = {}
    def factory(**kw): captured.update(kw); return object()
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    monkeypatch.setattr(clients.GeminiClient, "_client", None)
    monkeypatch.setattr(genai, "Client", factory)
    clients.GeminiClient.sdk()
    assert captured["http_options"].retry_options.attempts == 1


def test_errors_redact_provider_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    client = FakeLocal()
    def call(*a, **kw): raise ValueError("URL included fake-test-key")
    client._call = call
    result = client.generate("x", max_retries=0)
    assert "fake-test-key" not in result.error
    assert "[redacted]" in result.error


def runner_args(tmp_path):
    source = tmp_path / "dataset.jsonl"
    source.write_text("".join(json.dumps(dict(id=str(i), source="source", split="train",
                       question="1+1", gold="2", answer_type="number")) + "\n" for i in range(3)))
    return ["--tier", "local", "--data", str(source), "--responses-dir", str(tmp_path / "out")]


def test_runner_limit_stops_without_inventing_error_rows(tmp_path, monkeypatch):
    import scripts.run_models as runner
    monkeypatch.setattr(runner, "get_client", lambda tier: FakeLocal())
    result = runner.main(runner_args(tmp_path) + ["--max-requests", "1", "--deadline-seconds", "10",
                         "--max-total-output-tokens", "300", "--max-cost-usd", "0"])
    assert result == 1
    target = next((tmp_path / "out").rglob("local.jsonl"))
    assert len(target.read_text().splitlines()) == 1
    receipt = json.loads(next((tmp_path / "out").rglob("*.run.json")).read_text())
    assert receipt["status"] == "STOPPED_LIMIT"
    assert receipt["responses_written"] == 1
    assert receipt["limits"]["requests"] == 1


def test_runner_requires_limits_before_client(tmp_path, monkeypatch):
    import scripts.run_models as runner
    monkeypatch.setattr(runner, "get_client", lambda tier: pytest.fail("Must not load client"))
    with pytest.raises(ValueError, match="Live runs require"):
        runner.main(runner_args(tmp_path))


def test_dry_run_still_works_without_limits_and_never_loads_client(tmp_path, monkeypatch):
    import scripts.run_models as runner
    monkeypatch.setattr(runner, "get_client", lambda tier: pytest.fail("No client in dry-run"))
    runner.main(runner_args(tmp_path) + ["--dry-run"])
    assert not (tmp_path / "out").exists()


def test_resume_rejects_changed_model_before_reusing_responses(tmp_path, monkeypatch):
    import scripts.run_models as runner
    client = FakeLocal()
    monkeypatch.setattr(runner, "get_client", lambda tier: client)
    args = runner_args(tmp_path) + ["--max-requests", "3", "--deadline-seconds", "10",
                                "--max-total-output-tokens", "300", "--max-cost-usd", "0"]
    assert runner.main(args) == 0
    client.model = "different-local-model"
    with pytest.raises(ValueError, match="differs from current dataset"):
        runner.main(args)
    target = next((tmp_path / "out").rglob("local.jsonl"))
    assert len(target.read_text().splitlines()) == 3


def test_prompt_and_output_settings_are_bound_into_resume_identity(monkeypatch):
    import scripts.run_models as runner
    client = FakeLocal()
    original = runner.generation_fingerprint(client, {})
    assert runner.generation_fingerprint(client, {"max_output_tokens": 50}) != original
    monkeypatch.setattr(runner, "SYSTEM_SOLVER", "different solver prompt")
    assert runner.generation_fingerprint(client, {}) != original


def test_setup_existing_output_rejected_before_generation(tmp_path, monkeypatch):
    import scripts.check_setup as setup
    output = tmp_path / "existing.json"; output.write_text("sentinel")
    monkeypatch.setattr(setup, "check_ollama", lambda: None)
    monkeypatch.setattr(setup, "get_client", lambda tier: pytest.fail("No generation/client expected"))
    with pytest.raises(ValueError, match="overwrite"):
        setup.main(["--tiers", "local", "--json-output", str(output),
                    "--max-requests", "1", "--deadline-seconds", "10",
                    "--max-total-output-tokens", "100", "--max-cost-usd", "0"])
    assert output.read_text() == "sentinel"
