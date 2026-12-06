"""Verify admission before dispatch, durable spend and setup order; no network."""
from concurrent.futures import ThreadPoolExecutor
import json
import socket

import pytest
import requests

from scripts.audit_auxiliary_http import run_offline_audit
from src.auxiliary_http import AuxiliaryHttpClient
from src.run_limits import RunLimitExceeded, RunLimits


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Unit tests must not use network")
    monkeypatch.setattr(socket.socket, "connect", denied)


def limits(n=10):
    return RunLimits(max_requests=n, max_seconds=60, max_output_tokens=10, max_cost_usd=0)


def response(status=200, payload=None):
    value = requests.Response()
    value.status_code = status
    value._content = json.dumps(payload or {"models": []}).encode()
    value._content_consumed = True
    return value


@pytest.fixture
def sent(monkeypatch):
    calls = []
    def send(session, method, url, **kwargs):
        calls.append((method, url, kwargs))
        return response()
    monkeypatch.setattr(requests.Session, "request", send)
    return calls


@pytest.mark.parametrize("change", [{"max_requests": -1}, {"max_requests": True},
    {"max_requests": 1.5}, {"timeout": 0}, {"timeout": float("nan")},
    {"timeout": float("inf")}, {"timeout": True}])
def test_invalid_allocation_before_transport(tmp_path, sent, change):
    with pytest.raises(ValueError):
        AuxiliaryHttpClient(limits(), **(dict(max_requests=3, journal=tmp_path / "j") | change))
    assert not sent


@pytest.mark.parametrize("host", ["https://localhost:11434", "http://example.com",
    "http://user:secret@localhost:11434", "http://localhost:11434/api",
    "http://localhost:11434?key=secret", "http://localhost:11434#fragment"])
def test_bad_origin_rejected(tmp_path, sent, host):
    with pytest.raises(ValueError, match="loopback"):
        AuxiliaryHttpClient(limits(), max_requests=1, journal=tmp_path / "j", ollama_host=host)
    assert not sent


def test_ollama_status_counts_two_dispatches_and_shares_native_counter(tmp_path, sent):
    budget = limits()
    budget.reserve(output_tokens=5)
    with AuxiliaryHttpClient(budget, max_requests=2, journal=tmp_path / "j") as http:
        http.ollama_status().close()
        assert http.snapshot()["auxiliary_attempts"] == 2
    assert [c[0] for c in sent] == ["HEAD", "GET"]
    assert budget.snapshot()["requests"] == 3
    assert budget.snapshot()["output_tokens_reserved"] == 5
    assert all(c[2]["allow_redirects"] is False for c in sent)


def test_cap_one_blocks_get_after_head_before_transport(tmp_path, sent):
    budget = limits()
    with AuxiliaryHttpClient(budget, max_requests=1, journal=tmp_path / "j") as http:
        with pytest.raises(RunLimitExceeded, match="auxiliary_http_limit"):
            http.ollama_status()
        assert http.snapshot()["auxiliary_attempts"] == 1
    assert [c[0] for c in sent] == ["HEAD"] and budget.snapshot()["requests"] == 1


def test_shared_native_cap_also_blocks_auxiliary(tmp_path, sent):
    budget = limits(1)
    budget.reserve()
    with AuxiliaryHttpClient(budget, max_requests=3, journal=tmp_path / "j") as http:
        with pytest.raises(RunLimitExceeded, match="request_limit"):
            http.request("ollama_tags")
    assert not sent


def test_zero_auxiliary_allocation_sends_nothing(tmp_path, sent):
    with AuxiliaryHttpClient(limits(), max_requests=0, journal=tmp_path / "j") as http:
        with pytest.raises(RunLimitExceeded):
            http.request("ollama_tags")
    assert not sent


def test_journal_before_transport_and_timeout_keeps_spend_without_secret(tmp_path, monkeypatch):
    journal, calls = tmp_path / "j", []
    def send(session, method, url, **kwargs):
        events = [json.loads(line) for line in journal.read_text().splitlines()]
        assert events[-1]["event"] == "DISPATCH" and events[-1]["shared_requests"] == 1
        calls.append(method)
        raise requests.Timeout("URL contained synthetic-secret-sentinel")
    monkeypatch.setattr(requests.Session, "request", send)
    budget = limits()
    with AuxiliaryHttpClient(budget, max_requests=3, journal=journal) as http:
        with pytest.raises(requests.Timeout):
            http.request("groq_models", headers={"Authorization": "Bearer synthetic-secret-sentinel"})
        with pytest.raises(RunLimitExceeded):
            http.request("ollama_ps")
    assert budget.snapshot()["requests"] == 1 and len(calls) == 1
    assert "synthetic-secret-sentinel" not in journal.read_text()


@pytest.mark.parametrize("status", [204, 301, 302, 307, 401, 429, 500])
def test_non200_stops_without_redirect_or_retry(tmp_path, monkeypatch, status):
    calls = []
    def send(session, method, url, **kwargs):
        calls.append(method)
        assert kwargs["allow_redirects"] is False
        assert session.get_adapter(url).max_retries.total == 0
        return response(status)
    monkeypatch.setattr(requests.Session, "request", send)
    with AuxiliaryHttpClient(limits(), max_requests=3, journal=tmp_path / "j") as http:
        with pytest.raises(requests.HTTPError):
            http.request("groq_models")
        with pytest.raises(RunLimitExceeded):
            http.request("ollama_tags")
    assert len(calls) == 1


def test_deadline_and_transport_timeout(tmp_path, monkeypatch, sent):
    import src.run_limits as module
    now = [0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    budget = limits()
    with AuxiliaryHttpClient(budget, max_requests=3, timeout=90, journal=tmp_path / "j") as http:
        now[0] = 59
        http.request("ollama_tags")
        assert sent[-1][2]["timeout"] == 1
        now[0] = 60
        with pytest.raises(RunLimitExceeded, match="deadline"):
            http.request("ollama_tags")
    assert len(sent) == 1


def test_cannot_reopen_journal_to_reset_budget(tmp_path, sent):
    path = tmp_path / "j"
    with AuxiliaryHttpClient(limits(), max_requests=1, journal=path) as http:
        http.request("ollama_tags")
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        AuxiliaryHttpClient(limits(), max_requests=1, journal=path)
    assert path.read_bytes() == before and len(sent) == 1


def test_journal_failure_prevents_unrecorded_http(tmp_path, sent, monkeypatch):
    budget = limits()
    with AuxiliaryHttpClient(budget, max_requests=3, journal=tmp_path / "j") as http:
        original = http._event
        def fail(event, **fields):
            if event == "DISPATCH":
                raise OSError("disk unavailable")
            original(event, **fields)
        monkeypatch.setattr(http, "_event", fail)
        with pytest.raises(OSError):
            http.request("ollama_tags")
        with pytest.raises(RunLimitExceeded):
            http.request("ollama_ps")
    assert not sent and budget.snapshot()["requests"] == 1


def test_concurrent_diagnostics_cannot_overspend(tmp_path, sent):
    with AuxiliaryHttpClient(limits(3), max_requests=3, journal=tmp_path / "j") as http:
        def call(_):
            try:
                http.request("ollama_tags").close()
                return True
            except RunLimitExceeded:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            assert sum(pool.map(call, range(20))) == 3
    assert len(sent) == 3


@pytest.mark.parametrize("route,params", [("generation", None),
    ("groq_models", {"prompt": "not allowed"}), ("gemini_models", {"key": "secret"})])
def test_unreviewed_routes_and_params_rejected(tmp_path, sent, route, params):
    with AuxiliaryHttpClient(limits(), max_requests=3, journal=tmp_path / "j") as http:
        with pytest.raises(ValueError):
            http.request(route, params=params)
    assert not sent


def test_offline_fixture_cli_parity_and_no_overwrite(tmp_path):
    import scripts.audit_auxiliary_http as cli
    result = run_offline_audit()
    assert result["historical_actual_http"] == 204
    case = result["scenarios"][1]
    assert case["shared_spent"] == 203 and case["blocked_routes"] == ["ollama_ps"]
    output = tmp_path / "audit.json"
    assert cli.main(["--output", str(output)]) == 0
    assert json.loads(output.read_text()) == result
    with pytest.raises(ValueError, match="overwrite"):
        cli.main(["--output", str(output)])


def setup_args(tmp_path):
    return ["--tiers", "local", "--max-requests", "3", "--deadline-seconds", "60",
            "--max-total-output-tokens", "10", "--max-cost-usd", "0",
            "--auxiliary-journal", str(tmp_path / "setup.jsonl")]


def test_setup_missing_limits_or_journal_sends_nothing(tmp_path, sent):
    from scripts import check_setup
    with pytest.raises(ValueError, match="Live runs require"):
        check_setup.main(["--tiers", "local"])
    with pytest.raises(ValueError, match="auxiliary-journal"):
        check_setup.main(setup_args(tmp_path)[:-2])
    assert not sent


def test_setup_metadata_and_generation_share_limits(tmp_path, monkeypatch, sent):
    from scripts import check_setup
    from src.llm_client import BaseClient, LLMResponse, RateLimiter
    class FakeLocal(BaseClient):
        provider = "ollama"
        def __init__(self):
            self.tier, self.model = "local", "fake-local"
            self.cfg = {"price_in": 0, "price_out": 0}
            self.max_retries, self.max_output_tokens, self.timeout = 0, 10, 10
            self.limiter = RateLimiter(None)
        def _call(self, *args, **kwargs):
            return LLMResponse(tier="local", model=self.model, text="Đáp án: 39",
                               input_tokens=5, output_tokens=5)
    monkeypatch.setattr(check_setup, "get_client", lambda tier: FakeLocal())
    output = tmp_path / "out.json"
    assert check_setup.main(setup_args(tmp_path) + ["--json-output", str(output)]) == 0
    saved = json.loads(output.read_text())
    assert saved["limits"]["requests"] == 2
    assert saved["auxiliary_http"]["auxiliary_attempts"] == 1 and len(sent) == 1


def test_catalog_pages_each_counted_and_capped(tmp_path, monkeypatch):
    from scripts import check_setup
    calls = []
    def send(session, *args, **kwargs):
        calls.append(kwargs)
        return response(payload={"models": [], "nextPageToken": "next-page-sentinel"})
    monkeypatch.setattr(requests.Session, "request", send)
    monkeypatch.setattr(check_setup, "gemini_api_key", lambda: "synthetic-provider-key")
    budget = limits()
    with AuxiliaryHttpClient(budget, max_requests=2, journal=tmp_path / "j") as http:
        with pytest.raises(RunLimitExceeded):
            check_setup.list_models(http)
    assert len(calls) == 2 and budget.snapshot()["requests"] == 2
    assert "next-page-sentinel" not in (tmp_path / "j").read_text()
