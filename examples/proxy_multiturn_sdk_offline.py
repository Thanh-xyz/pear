"""Finite OpenAI SDK/HTTP parity demo using ASGI only; no credentials needed."""
from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
from openai import AsyncOpenAI

from proxy.app import create_app


def conversation(history: str = "original", final: str = "  Solve x + 2 = 5\n") -> list[dict[str, str]]:
    return [
        {"role": "system", "content": f"System context: {history}"},
        {"role": "user", "content": f"Earlier question: {history}"},
        {"role": "assistant", "content": f"Earlier answer: {history}"},
        {"role": "user", "content": final},
        {"role": "assistant", "content": "Trailing assistant is NOT the question"},
    ]


class PipelineSpy:
    """Bounded synthetic pipeline; usage is fixture data, not provider telemetry."""

    def __init__(self, max_calls: int = 2) -> None:
        self.max_calls = max_calls
        self.calls: list[dict[str, Any]] = []

    def answer(self, question: str, *, mode: str, force_tier: str | None) -> dict[str, Any]:
        if len(self.calls) >= self.max_calls:
            raise AssertionError("Finite pipeline call budget exceeded")
        self.calls.append(dict(question=question, mode=mode, force_tier=force_tier))
        tier = force_tier or "flash"
        return {
            "answer": f"[SYNTHETIC {tier}:{mode}] {question}",
            "tier": tier,
            "mode": mode,
            "tokens_in": 11,
            "tokens_out": 7,
            "cost_usd": None,
            "latency_ms": None,
            "router_ms": None,
            "cached": False,
            "route_reason": "forced" if force_tier else "synthetic_auto",
            "trace": [{"step": "synthetic", "tier": tier}],
        }


def stable_completion(body: dict[str, Any]) -> dict[str, Any]:
    """Ignore only per-request identity/time; retain the whole wire envelope."""
    return {key: value for key, value in body.items() if key not in {"id", "created"}}


async def compare_transports(messages: list[dict[str, str]], *, model: str = "auto", mode: str = "full") -> dict[str, Any]:
    spy = PipelineSpy()
    app = create_app(pipeline=spy)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://offline.invalid", trust_env=False,
        ) as http:
            # Explicit placeholders: do not discover an API key, org or project.
            async with AsyncOpenAI(
                api_key="offline-placeholder", organization="offline", project="offline",
                base_url="http://offline.invalid/v1", http_client=http, max_retries=0,
            ) as sdk:
                # Raw SDK response preserves the exact envelope (including x_router).
                raw = await sdk.chat.completions.with_raw_response.create(
                    model=model, messages=messages, extra_body={"mode": mode},
                )
                parsed = raw.parse()
                sdk_body = raw.http_response.json()
                response = await http.post("/v1/chat/completions", json={
                    "model": model, "mode": mode, "messages": messages,
                })
                response.raise_for_status()
                http_body = response.json()
    assert stable_completion(sdk_body) == stable_completion(http_body)
    assert parsed.choices[0].message.content == http_body["choices"][0]["message"]["content"]
    assert parsed.model == http_body["model"]
    assert parsed.usage.model_dump() == http_body["usage"]
    assert parsed.model_extra["x_router"] == http_body["x_router"]
    return {"completion": stable_completion(sdk_body), "calls": spy.calls}


def main() -> None:
    print(json.dumps(asyncio.run(compare_transports(conversation())), indent=2))


if __name__ == "__main__":
    main()
