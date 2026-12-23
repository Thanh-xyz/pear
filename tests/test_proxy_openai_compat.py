"""Offline OpenAI Chat Completions compatibility and container config tests."""
from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app
from proxy.store import RequestStore

ROOT = Path(__file__).resolve().parent.parent


class FakePipeline:
    """Offline fake pipeline recording calls without network or API access."""

    def __init__(self, store: RequestStore) -> None:
        self.store = store
        self.calls: list[dict[str, Any]] = []

    def answer(
        self,
        question: str,
        *,
        mode: str = "full",
        force_tier: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append({"question": question, "mode": mode, "force_tier": force_tier})
        tier = force_tier or "flash"
        cost_usd = 0.0 if tier == "local" else 0.0002
        self.store.log_request(
            question_hash=f"hash-{len(self.calls)}",
            tier=tier,
            route_reason="forced" if force_tier else "auto_router",
            cached=False,
            cost=cost_usd,
            latency_ms=12.5,
            router_ms=1.2,
            mode=mode,
            tokens_in=10,
            tokens_out=20,
        )
        return {
            "answer": f"[{tier}:{mode}] {question}",
            "tier": tier,
            "route_reason": "forced" if force_tier else "auto_router",
            "cached": False,
            "cost_usd": cost_usd,
            "latency_ms": 12.5,
            "router_ms": 1.2,
            "mode": mode,
            "tokens_in": 10,
            "tokens_out": 20,
            "trace": [{"step": "mock", "tier": tier}],
        }


@pytest.fixture()
def client() -> tuple[TestClient, FakePipeline]:
    store = RequestStore(":memory:")
    pipeline = FakePipeline(store)
    app = create_app(pipeline=pipeline, store=store, always_pro_cost_per_req=0.001)
    with TestClient(app) as test_client:
        yield test_client, pipeline
    store.close()


@pytest.mark.parametrize(
    ("requested_model", "expected_tier", "expected_force_tier"),
    [
        ("auto", "flash", None),
        ("local", "local", "local"),
        ("flash", "flash", "flash"),
        ("pro", "pro", "pro"),
    ],
)
def test_chat_completions_models_and_schema(
    client: tuple[TestClient, FakePipeline],
    requested_model: str,
    expected_tier: str,
    expected_force_tier: str | None,
) -> None:
    test_client, pipeline = client
    resp = test_client.post(
        "/v1/chat/completions",
        json={
            "model": requested_model,
            "messages": [{"role": "user", "content": "Solve x + 2 = 5"}],
        },
    )
    assert resp.status_code == 200
    body = resp.json()

    assert body["id"].startswith("chatcmpl-")
    assert body["object"] == "chat.completion"
    assert isinstance(body["created"], int)
    assert body["model"] == expected_tier

    assert len(body["choices"]) == 1
    choice = body["choices"][0]
    assert choice["index"] == 0
    assert choice["finish_reason"] == "stop"
    assert choice["message"]["role"] == "assistant"
    assert choice["message"]["content"] == f"[{expected_tier}:full] Solve x + 2 = 5"

    assert body["usage"] == {
        "prompt_tokens": 10,
        "completion_tokens": 20,
        "total_tokens": 30,
    }
    assert body["x_router"]["requested_model"] == requested_model
    assert body["x_router"]["tier"] == expected_tier
    assert body["x_router"]["cached"] is False
    assert body["x_router"]["mode"] == "full"
    assert isinstance(body["x_router"]["trace"], list)

    assert pipeline.calls[-1]["force_tier"] == expected_force_tier


def test_chat_completions_extracts_last_user_message(
    client: tuple[TestClient, FakePipeline],
) -> None:
    test_client, pipeline = client
    resp = test_client.post(
        "/v1/chat/completions",
        json={
            "model": "auto",
            "mode": "hint",
            "messages": [
                {"role": "system", "content": "You are a math tutor."},
                {"role": "user", "content": "First question"},
                {"role": "assistant", "content": "First answer"},
                {"role": "user", "content": "  Final question  "},
                {"role": "assistant", "content": "Trailing assistant"},
            ],
        },
    )
    assert resp.status_code == 200
    assert pipeline.calls[-1] == {
        "question": "Final question",
        "mode": "hint",
        "force_tier": None,
    }


@pytest.mark.parametrize(
    ("payload", "expected_status"),
    [
        ({"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]}, 400),
        ({"model": "auto", "mode": "invalid", "messages": [{"role": "user", "content": "hi"}]}, 400),
        ({"model": "auto", "messages": [{"role": "system", "content": "hi"}]}, 400),
        ({"model": "auto", "messages": [{"role": "user", "content": "   "}]}, 400),
        ({"model": "auto"}, 422),
    ],
)
def test_chat_completions_invalid_inputs(
    client: tuple[TestClient, FakePipeline],
    payload: dict[str, Any],
    expected_status: int,
) -> None:
    test_client, _ = client
    resp = test_client.post("/v1/chat/completions", json=payload)
    assert resp.status_code == expected_status


def test_health_and_stats_endpoints(client: tuple[TestClient, FakePipeline]) -> None:
    test_client, _ = client

    health = test_client.get("/health")
    assert health.status_code == 200
    assert health.json() == {
        "status": "ok",
        "pipeline_configured": True,
        "store_configured": True,
    }

    stats_before = test_client.get("/stats")
    assert stats_before.status_code == 200
    assert stats_before.json()["total_requests"] == 0

    test_client.post(
        "/v1/chat/completions",
        json={"model": "local", "messages": [{"role": "user", "content": "2+2"}]},
    )

    stats_after = test_client.get("/stats")
    assert stats_after.status_code == 200
    data = stats_after.json()
    assert data["total_requests"] == 1
    assert data["tier_counts"]["local"] == 1


def test_dockerfile_security_and_runtime_contract() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^FROM\s+python:3\.(10|11)-slim", dockerfile, re.MULTILINE)
    assert "requirements.txt" in dockerfile
    assert re.search(r"^USER\s+(?!root\b)\S+", dockerfile, re.MULTILINE)
    assert "HEALTHCHECK" in dockerfile
    assert "http://127.0.0.1:8000/health" in dockerfile
    assert "proxy.app:create_app" in dockerfile
    assert "--factory" in dockerfile
    assert "configs/models.yaml" in dockerfile
    assert "AIza" not in dockerfile
    assert "sk-" not in dockerfile


def test_dockerignore_excludes_sensitive_and_large_paths() -> None:
    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    entries = {line.strip() for line in dockerignore.splitlines() if line.strip() and not line.strip().startswith("#")}
    required = {
        ".git",
        ".env",
        ".env.*",
        ".secrets",
        ".venv",
        "data/responses",
        "data/processed/autopilot",
        "docs",
        "tests",
        "__pycache__",
        "*.pyc",
    }
    assert required.issubset(entries)
