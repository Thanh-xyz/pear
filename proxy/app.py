"""FastAPI interface for the three-tier math tutor proxy."""
from __future__ import annotations

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from threading import Lock
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

_TIERS = ("local", "flash", "pro")
_MODELS = ("auto", *_TIERS)


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    model: str = "auto"
    messages: list[ChatMessage]
    mode: str = "full"
    temperature: float | None = None
    max_tokens: int | None = None


def _last_user_question(messages: list[ChatMessage]) -> str:
    for message in reversed(messages):
        if message.role == "user" and (question := message.content.strip()):
            return question
    raise HTTPException(status_code=400, detail="A non-empty user message is required.")


def _completion(req: ChatCompletionRequest, res: dict[str, Any]) -> dict[str, Any]:
    prompt_tokens = res.get("tokens_in")
    completion_tokens = res.get("tokens_out")
    total_tokens = None
    if prompt_tokens is not None and completion_tokens is not None:
        total_tokens = prompt_tokens + completion_tokens

    return {
        "id": f"chatcmpl-{uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": res["tier"],
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": res["answer"]},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
        },
        "x_router": {
            "requested_model": req.model,
            "tier": res["tier"],
            "route_reason": res.get("route_reason"),
            "cached": bool(res.get("cached", False)),
            "cost_usd": res.get("cost_usd"),
            "latency_ms": res.get("latency_ms"),
            "router_ms": res.get("router_ms"),
            "mode": res.get("mode", req.mode),
            "trace": res.get("trace", []),
        },
    }


def create_app(
    *,
    pipeline: Any | None = None,
    store: Any | None = None,
    always_pro_cost_per_req: float | None = None,
) -> FastAPI:
    """Create a lazy in-memory request log unless a pipeline or store is supplied."""
    pipeline_store = getattr(pipeline, "store", None)
    if pipeline is not None and store is not None and pipeline_store is not None and pipeline_store is not store:
        raise ValueError("Conflicting store: pipeline.store differs from explicit store")
    owns_store = pipeline is None and store is None
    init_lock = Lock()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        nonlocal pipeline, store
        try:
            yield
        finally:
            if owns_store and store is not None:
                store.close()
                pipeline = store = None

    app = FastAPI(lifespan=lifespan)

    def resolve_store() -> Any | None:
        return store if store is not None else getattr(pipeline, "store", None)

    def get_pipeline() -> Any:
        nonlocal pipeline, store
        # Concurrent first requests must share one cache and request log.
        with init_lock:
            if pipeline is None:
                from proxy.pipeline import ProxyPipeline

                if store is None:
                    from proxy.store import RequestStore

                    store = RequestStore(":memory:")
                pipeline = ProxyPipeline(store=store)
            return pipeline

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "pipeline_configured": pipeline is not None,
            "store_configured": resolve_store() is not None,
        }

    @app.get("/stats")
    def stats() -> dict[str, Any]:
        resolved_store = resolve_store()
        if resolved_store is not None:
            return resolved_store.get_stats(always_pro_cost_per_req=always_pro_cost_per_req)
        return {
            "total_requests": 0,
            "tier_counts": dict.fromkeys(_TIERS, 0),
            "tier_percentages": dict.fromkeys(_TIERS),
            "total_cost_usd": None,
            "known_cost_usd": None,
            "unknown_cost_requests": 0,
            "latency_ms_p50": None,
            "latency_ms_p95": None,
            "cache_hits": 0,
            "cache_hit_rate": None,
            "estimated_savings_vs_always_pro_usd": None,
            "estimated_savings_pct": None,
        }

    @app.post("/v1/chat/completions")
    def chat_completions(req: ChatCompletionRequest) -> dict[str, Any]:
        if req.model not in _MODELS:
            raise HTTPException(status_code=400, detail=f"model must be one of {', '.join(_MODELS)}")
        if req.mode not in ("full", "hint"):
            raise HTTPException(status_code=400, detail="mode must be full or hint")
        question = _last_user_question(req.messages)
        force_tier = None if req.model == "auto" else req.model
        res = get_pipeline().answer(question, mode=req.mode, force_tier=force_tier)
        return _completion(req, res)

    return app


app = create_app()
