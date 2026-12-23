"""Real demo methods, ASGI endpoints, pipeline, chain, cache and SQLite offline."""
import builtins
from pathlib import Path
import runpy
import socket
import sqlite3

import httpx
import pytest

from examples.offline_demo import create_offline_demo


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    from demo.app import ProxyDemoClient
    from src.chains import chain
    import src.llm_client

    def denied(*args, **kwargs):
        raise AssertionError("Network/model/default transport/download forbidden")

    for name in ("connect", "connect_ex", "bind", "listen"):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
        monkeypatch.setattr(socket, name, denied)
    monkeypatch.setattr(ProxyDemoClient, "_http", denied)
    monkeypatch.setattr(chain, "_default_client_factory", denied)
    monkeypatch.setattr(src.llm_client, "get_client", denied)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", denied)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", denied)
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.split(".")[0] in {"transformers", "sentence_transformers", "huggingface_hub", "gradio", "uvicorn"}:
            denied()
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)


def test_import_is_lazy(monkeypatch, tmp_path):
    import proxy.app

    def denied(*args, **kwargs):
        raise AssertionError("Import must not allocate app/database/file")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(proxy.app, "create_app", denied)
    monkeypatch.setattr(sqlite3, "connect", denied)
    monkeypatch.setattr(builtins, "open", denied)
    path = Path(__file__).resolve().parents[1] / "examples/offline_demo.py"
    namespace = runpy.run_path(str(path))
    assert callable(namespace["create_offline_demo"])
    assert "app" not in namespace
    assert list(tmp_path.iterdir()) == []


def test_ask_cache_mode_and_forced_tier_isolation():
    with create_offline_demo() as client:
        q = "Tính 2 + 3 × 4."
        assert client.get_health()["pipeline_configured"]
        assert client.get_stats()["total_requests"] == 0
        first = client.ask(q)
        assert first["tier"] == "flash" and not first["cached"]
        assert first["cost_usd"] is None
        assert set(first["usage"].values()) == {None}
        assert first["trace"][0]["cost_usd"] is None
        replay = client.ask(q)
        assert replay["cached"] and replay["answer"] == first["answer"]
        assert len(client.synthetic_generation.calls) == 1
        hint = client.ask(q, mode="hint")
        assert not hint["cached"] and hint["answer"] != first["answer"]
        assert client.ask(q, mode="hint")["cached"]
        for tier in ("local", "flash", "pro", "pro"):
            forced = client.ask(q, model=tier)
            assert forced["tier"] == tier and not forced["cached"]
            assert forced["route_reason"] == f"forced:{tier}"
            assert forced["cost_usd"] is None
        # Forced requests must neither consume nor overwrite the auto entry.
        assert client.ask(q)["answer"] == first["answer"]
        assert client.ask(q, mode="hint")["answer"] == hint["answer"]
        stats = client.get_stats()
        assert stats["total_requests"] == 10
        assert stats["cache_hits"] == 4
        assert stats["unknown_cost_requests"] == 6
        assert stats["total_cost_usd"] is None
        assert stats["estimated_savings_pct"] is None
        assert stats["tier_counts"] == {"local": 1, "flash": 7, "pro": 2}


@pytest.mark.parametrize("passes", [True, False])
def test_compare_verified_hint_and_rejection(passes, monkeypatch):
    with create_offline_demo(verify_passes=passes) as client:
        # Observe the internal result separately: parsed outputs and errors
        # belong to the pipeline, never to the public hint trace allowlist.
        internal_results = []
        forced = client.offline_pipelines.forced
        original_answer = forced.answer

        def capture_answer(*args, **kwargs):
            response = original_answer(*args, **kwargs)
            internal_results.append(response)
            return response

        monkeypatch.setattr(forced, "answer", capture_answer)
        result = client.compare_auto_vs_pro("Tính 7 + 8.", mode="hint")
        assert result["auto"]["tier"] == "flash"
        pro = result["pro"]
        assert pro["tier"] == "pro" and not pro["cached"]
        assert result["cost_saved_usd"] is None
        assert result["cost_saved_pct"] is None
        assert pro["cost_usd"] is None
        assert set(pro["usage"].values()) == {None}
        steps = [step["step"] for step in pro["trace"]]
        assert steps[:3] == ["analyze", "solve", "verify"]
        assert len(internal_results) == 1
        internal = internal_results[0]
        assert internal["trace"][0]["parsed_json"]["ke_hoach"]
        assert internal["trace"][2]["parsed_json"]["hop_le"] is passes
        public_keys = {
            "step", "tier", "match_type", "attempt", "input_tokens",
            "output_tokens", "thinking_tokens", "cost_usd", "latency_s",
            "latency_ms", "similarity",
        }
        assert all(set(step) <= public_keys for step in pro["trace"])
        assert "FIXTURE_ONLY" not in str(pro)
        if passes:
            assert steps == ["analyze", "solve", "verify", "tutor"]
            assert pro["answer"].startswith("[SYNTHETIC hint]")
            assert "FIXTURE_ONLY" not in pro["answer"]
        else:
            assert "tutor" not in steps
            assert internal["error"] == "verify_failed"
            assert internal["trace"][-1]["error"] == "verify_failed"
            assert "không vượt qua" in pro["answer"]
        assert client.get_stats()["total_requests"] == 2


def test_context_closes_resources_on_exception():
    with pytest.raises(ValueError, match="intentional"):
        with create_offline_demo() as client:
            client.ask("Tính 1 + 2.")
            store = client.offline_pipelines.store
            raise ValueError("intentional")
    with pytest.raises(RuntimeError, match="closed"):
        client.get_stats()
    with pytest.raises(sqlite3.ProgrammingError):
        store.get_stats()
