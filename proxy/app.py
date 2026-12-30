"""FastAPI interface for the three-tier math tutor proxy."""
from __future__ import annotations

import math
import os
import sys
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from threading import Lock
from typing import Any, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictBool

_TIERS = ("local", "flash", "pro")
_MODELS = ("auto", *_TIERS)


class PipelineFailure(Exception):
    """A dependency failed; its private payload must not become a completion."""


def _reject_failed_result(res: Any) -> None:
    if not isinstance(res, dict):
        raise PipelineFailure
    answer = res.get("answer")
    error = res.get("error")
    if (error is not None and not (type(error) is str and error == "")) or (
        not isinstance(answer, str) or not answer.strip()
    ):
        raise PipelineFailure


class ChatMessage(BaseModel):
    # Only role/content are supported; never silently discard tool metadata.
    model_config = ConfigDict(extra="forbid")

    # Tool/function conversations are unsupported; validate before dispatch.
    role: Literal["system", "user", "assistant"]
    content: str


class ChatCompletionRequest(BaseModel):
    # Reject unknown top-level options before the handler resolves lazy state.
    model_config = ConfigDict(extra="forbid")

    model: str = "auto"
    messages: list[ChatMessage]
    mode: str = "full"
    temperature: float | None = None
    max_tokens: int | None = None
    stream: StrictBool = False


def _last_user_question(messages: list[ChatMessage]) -> str:
    for message in reversed(messages):
        if message.role == "user":
            if question := message.content.strip():
                return question
            # The latest user turn is authoritative, even when it is empty.
            break
    raise HTTPException(status_code=400, detail="A non-empty user message is required.")


def _hint_trace_metadata(trace: Any) -> list[dict[str, Any]]:
    """Copy only public scalar metadata; never expose internal chain content.

    This is an allowlist, not a content-key denylist: future trace fields and
    nested values must not silently become part of the hint HTTP contract.
    Free-form errors and parsed model outputs are deliberately not public.
    """
    if not isinstance(trace, list):
        return []
    labels = {"step", "tier", "match_type"}
    counts = {"attempt", "input_tokens", "output_tokens", "thinking_tokens"}
    measurements = {"cost_usd", "latency_s", "latency_ms", "similarity"}
    public = []
    for step in trace:
        if not isinstance(step, dict):
            continue
        metadata = {}
        for key, value in step.items():
            if key in labels and isinstance(value, str):
                metadata[key] = value
            elif key in counts | measurements:
                if value is None:
                    metadata[key] = None
                elif key in counts and type(value) is int and value >= 0:
                    metadata[key] = value
                elif (key in measurements and type(value) in (int, float)
                      # Compare before isfinite: converting an unbounded int
                      # to float inside isfinite can raise OverflowError.
                      and 0 <= value <= sys.float_info.max
                      and math.isfinite(value)):
                    metadata[key] = value
        public.append(metadata)
    return public


def _completion_measurement(value: Any) -> int | float | None:
    """Keep measured nonnegative finite numbers; unknown is not zero."""
    # Check the range before isfinite, which can overflow on unbounded ints.
    if (type(value) in (int, float)
            and 0 <= value <= sys.float_info.max
            and math.isfinite(value)):
        return value
    return None


def _completion(req: ChatCompletionRequest, res: dict[str, Any]) -> dict[str, Any]:
    _reject_failed_result(res)
    cached = res.get("cached", False)
    # Cache telemetry is a boolean contract, not Python truthiness. Reject
    # malformed pipeline output before building or exposing the completion.
    if type(cached) is not bool:
        raise HTTPException(status_code=500, detail="Invalid pipeline cache metadata.")
    prompt_tokens = res.get("tokens_in")
    completion_tokens = res.get("tokens_out")
    # Injected pipelines are not a trusted telemetry source. Do not coerce
    # strings/floats/bools, or turn unknown/invalid usage into a measured zero.
    if type(prompt_tokens) is not int or prompt_tokens < 0:
        prompt_tokens = None
    if type(completion_tokens) is not int or completion_tokens < 0:
        completion_tokens = None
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
            "cached": cached,
            "cost_usd": _completion_measurement(res.get("cost_usd")),
            "latency_ms": _completion_measurement(res.get("latency_ms")),
            "router_ms": _completion_measurement(res.get("router_ms")),
            "mode": res.get("mode", req.mode),
            "trace": (
                _hint_trace_metadata(res.get("trace"))
                if req.mode == "hint" or res.get("mode") == "hint"
                else res.get("trace", [])
            ),
        },
    }


def create_app(
    *,
    pipeline: Any | None = None,
    store: Any | None = None,
    always_pro_cost_per_req: float | None = None,
) -> FastAPI:
    """Create a lazy in-memory request log unless a pipeline or store is supplied."""
    # Router construction remains lazy: importing the ASGI module must not load
    # torch/model assets. A directory opt-in preserves the historical fixed-pro
    # policy when no router configuration is provided.
    router_dir = os.environ.get("PROXY_ROUTER_DIR")
    router_backend_configured = "PROXY_ROUTER_BACKEND" in os.environ
    router_backend = os.environ.get("PROXY_ROUTER_BACKEND", "pytorch_int8")
    raw_threshold = os.environ.get("PROXY_THRESHOLD")
    if router_backend not in ("pytorch", "pytorch_int8", "onnx"):
        raise ValueError(
            "PROXY_ROUTER_BACKEND must be one of ('pytorch', 'pytorch_int8', 'onnx')"
        )
    if router_backend_configured and router_dir is None:
        raise ValueError("PROXY_ROUTER_DIR is required when PROXY_ROUTER_BACKEND is set")
    try:
        threshold = 0.5 if raw_threshold is None else float(raw_threshold)
    except (TypeError, ValueError) as exc:
        raise ValueError("PROXY_THRESHOLD must be a finite number in [0,1]") from exc
    from src.routers.base import validate_threshold

    try:
        threshold = validate_threshold(threshold)
    except ValueError as exc:
        raise ValueError("PROXY_THRESHOLD must be a finite number in [0,1]") from exc
    if router_dir is not None and not router_dir.strip():
        raise ValueError("PROXY_ROUTER_DIR must be a nonempty path")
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

    @app.exception_handler(PipelineFailure)
    async def pipeline_failure_handler(request: Any, exc: PipelineFailure) -> JSONResponse:
        return JSONResponse(status_code=502, content={"error": {
            "message": "The answer dependency failed to produce a valid response.",
            "type": "upstream_error", "param": None, "code": "pipeline_failed",
        }})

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
                options: dict[str, Any] = {"store": store}
                if router_dir is not None:
                    from src.routers.phobert import PhoBERTRouter

                    options.update(
                        router=PhoBERTRouter(
                            model_dir=router_dir,
                            backend=router_backend,
                            word_segment=False,
                            max_length=256,
                        ),
                        threshold=threshold,
                    )
                elif raw_threshold is not None:
                    options["threshold"] = threshold
                pipeline = ProxyPipeline(**options)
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
        if req.stream:
            raise HTTPException(
                status_code=400,
                detail="Streaming is not supported. Omit stream or set stream=false.",
            )
        unsupported = [
            name for name in ("temperature", "max_tokens")
            if getattr(req, name) is not None
        ]
        if unsupported:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Unsupported generation options: {', '.join(unsupported)}. "
                    "Omit these fields or set them to null; the proxy uses "
                    "server-configured generation settings."
                ),
            )
        if req.model not in _MODELS:
            raise HTTPException(status_code=400, detail=f"model must be one of {', '.join(_MODELS)}")
        if req.mode not in ("full", "hint"):
            raise HTTPException(status_code=400, detail="mode must be full or hint")
        question = _last_user_question(req.messages)
        force_tier = None if req.model == "auto" else req.model
        try:
            res = get_pipeline().answer(question, mode=req.mode, force_tier=force_tier)
        except Exception:
            # Do not serialize exception messages, provider text or private trace.
            raise PipelineFailure from None
        return _completion(req, res)

    return app


app = create_app()
