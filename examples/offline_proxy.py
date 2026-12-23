"""Synthetic, dependency-injected proxy; import has no runtime side effects.

Run explicitly with uvicorn examples.offline_proxy:create_app --factory.
Nothing in this example is a model prediction or a measured provider usage.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from hashlib import sha256
from typing import Any, Callable


class SyntheticRouter:
    """Always choose flash (index 1); not a trained routing model."""

    def route(self, questions: list[str], threshold: float) -> list[int]:
        return [1] * len(questions)


def synthetic_encoder(text: str) -> list[float]:
    """A deterministic placeholder, NOT a semantic embedding model."""
    return [float(byte) for byte in sha256(text.encode("utf-8")).digest()]


class SyntheticClient:
    def __init__(self, tier: str) -> None:
        self.tier = tier

    def generate(self, prompt: str) -> dict[str, Any]:
        return {
            "text": f"[SYNTHETIC {self.tier}] Not a mathematical solution.\n{prompt}",
            "input_tokens": None,
            "output_tokens": None,
            "thinking_tokens": None,
            "cost_usd": None,
            "latency_s": None,
            "error": None,
        }


def create_app(
    *,
    client_factory: Callable[[str], Any] | None = None,
    router: Any | None = None,
    encoder: Callable[[str], Any] | None = None,
) -> Any:
    """Construct only fake dependencies and an owned, lifespan-closed memory DB.

    All three inference dependencies are explicit and replaceable. Callers that
    inject replacements are responsible for keeping those replacements offline.
    Cache is deliberately disabled: the hash encoder is not semantic, and this
    demo does not assert cache isolation or cache quality.
    """
    from proxy.app import create_app as create_proxy_app
    from proxy.pipeline import ProxyPipeline
    from proxy.store import RequestStore
    from src.cache import SemanticCache

    store = RequestStore(":memory:")
    try:
        pipeline = ProxyPipeline(
            client_factory=SyntheticClient if client_factory is None else client_factory,
            router=SyntheticRouter() if router is None else router,
            cache=SemanticCache(encoder=synthetic_encoder if encoder is None else encoder),
            store=store,
            enable_cache=False,
            pro_chain_config="C1",
        )
        app = create_proxy_app(pipeline=pipeline, store=store)
    except BaseException:
        store.close()
        raise

    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app: Any):
        try:
            async with original_lifespan(app):
                yield
        finally:
            store.close()

    app.router.lifespan_context = lifespan
    app.state.offline_pipeline = pipeline
    return app
