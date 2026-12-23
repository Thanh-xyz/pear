"""Offline-only rehearsal of the UI fixtures, not model-quality evaluation."""
import builtins
from contextlib import contextmanager
from hashlib import sha256
import json
import socket

import httpx
import pytest

from demo import app as demo_app
from examples import demo_tour_offline as tour


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    from src.chains import chain
    import src.llm_client

    def denied(*args, **kwargs):
        raise AssertionError("Network/model/download/server forbidden")

    for name in ("connect", "connect_ex", "bind", "listen", "sendto"):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
        monkeypatch.setattr(socket, name, denied)
    monkeypatch.setattr(demo_app.ProxyDemoClient, "_http", denied)
    monkeypatch.setattr(chain, "_default_client_factory", denied)
    monkeypatch.setattr(src.llm_client, "get_client", denied)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", denied)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", denied)
    original = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name.split(".")[0] in {"transformers", "sentence_transformers", "huggingface_hub", "gradio", "uvicorn"}:
            denied()
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded)


def test_both_tours_cold_and_independent(monkeypatch):
    original = tour.create_offline_demo
    clients, payloads = [], []

    @contextmanager
    def tracked():
        with original() as client:
            clients.append(client)
            transport = client._transport

            def record(method, path, payload):
                if method == "POST":
                    payloads.append(payload)
                return transport(method, path, payload)

            client._transport = record
            yield client

    monkeypatch.setattr(tour, "create_offline_demo", tracked)
    for mode in ("full", "hint"):
        result = tour.run_tour(mode)
        assert result["initial_store_requests"] == 0
        assert result["total_requests"] == 10
        turns = result["turns"]
        assert [t["id"] for t in turns] == [q["id"] for q in demo_app.DEMO_QUESTIONS]
        assert not turns[0]["cached"] and turns[0]["generator_calls_delta"] > 0
        assert turns[-1]["cached"] and turns[-1]["generator_calls_delta"] == 0
        assert turns[0]["question_sha256"] == turns[-1]["question_sha256"]
        assert result["cache_hits"] >= 1
        assert result["generator_calls"] == sum(t["generator_calls_delta"] for t in turns)
        for turn, question in zip(turns, demo_app.DEMO_QUESTIONS):
            assert turn["synthetic_difficulty"] == question["difficulty"]
            assert turn["question_sha256"] == sha256(question["question"].encode()).hexdigest()
            assert turn["mode"] == mode and turn["requested_model"] == "auto"
            assert turn["tier"] == "flash"  # actual synthetic router, NOT difficulty
            assert turn["cost_usd"] is None and turn["latency_ms"] is None
            assert all(set(step) <= {"step", "tier"} for step in turn["trace"])
        text = json.dumps(result)
        for forbidden in ("FIXTURE_ONLY", "parsed_json", "ke_hoach", "solution", "prompt"):
            assert forbidden not in text
        actual = payloads[-10:]
        assert [p["messages"][0]["content"] for p in actual] == [q["question"] for q in demo_app.DEMO_QUESTIONS]
        assert all(p["mode"] == mode and p["model"] == "auto" for p in actual)
    assert clients[0].offline_pipelines.store is not clients[1].offline_pipelines.store
    assert clients[0].offline_pipelines.auto._caches is not clients[1].offline_pipelines.auto._caches
    for client in clients:
        with pytest.raises(RuntimeError, match="closed"):
            client.get_stats()


def test_reads_current_ui_questions(monkeypatch):
    questions = [dict(q) for q in demo_app.DEMO_QUESTIONS]
    questions[0]["question"] = questions[-1]["question"] = "Câu synthetic mới 48 + 19?"
    monkeypatch.setattr(demo_app, "DEMO_QUESTIONS", tuple(questions))
    result = tour.run_tour("hint")
    assert result["turns"][0]["question_sha256"] == sha256(questions[0]["question"].encode()).hexdigest()


@pytest.mark.parametrize("change", ["id", "difficulty", "repeat", "count"])
def test_ui_contract_drift_rejected(monkeypatch, change):
    questions = [dict(q) for q in demo_app.DEMO_QUESTIONS]
    if change == "count":
        questions.pop()
    elif change == "repeat":
        questions[-1]["question"] = "Not a repeat"
    else:
        questions[0][change] = "changed"
    monkeypatch.setattr(demo_app, "DEMO_QUESTIONS", tuple(questions))
    with pytest.raises(ValueError, match="contract changed"):
        tour.run_tour()


def test_invalid_mode():
    with pytest.raises(ValueError, match="mode"):
        tour.run_tour("invalid")


def test_cli_both(capsys):
    tour.main([])
    result = json.loads(capsys.readouterr().out)
    assert [t["mode"] for t in result["tours"]] == ["full", "hint"]
    assert all(len(t["turns"]) == 10 for t in result["tours"])
