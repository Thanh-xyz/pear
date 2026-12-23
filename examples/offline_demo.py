"""Offline demo client -> HTTPX ASGI -> real pipeline, never a UI/server.

All model responses and routing decisions are SYNTHETIC, not predictions.
Only explicit context entry allocates an in-memory database and event loop.
"""
from __future__ import annotations

import asyncio
from contextlib import closing, contextmanager
from threading import Lock


class SyntheticGeneration:
    """Prompt-specific fixtures; Verify is scripted, not mathematical review."""

    def __init__(self, *, verify_passes=True):
        self.verify_passes = verify_passes
        self.calls = []
        self._lock = Lock()

    def client(self, tier):
        owner = self

        class Client:
            def generate(self, prompt):
                import json

                if prompt.startswith("Bạn là trợ lý phân tích"):
                    step = "analyze"
                    text = json.dumps({
                        "dang_bai": "SYNTHETIC fixture",
                        "kien_thuc": ["Thứ tự phép tính"],
                        "ke_hoach": ["Xét phép nhân trước"],
                    }, ensure_ascii=False)
                elif prompt.startswith("Bạn là giám khảo"):
                    step = "verify"
                    text = json.dumps({"hop_le": owner.verify_passes,
                                       "loi": "" if owner.verify_passes else "SYNTHETIC rejection"})
                elif prompt.startswith("Bạn là gia sư Toán tiếng Việt tận tâm"):
                    step = "tutor"
                    text = "[SYNTHETIC hint] Em sẽ thực hiện phép tính nào trước?"
                elif "Chỉ gợi ý bước đầu tiên" in prompt:
                    step = "hint"
                    text = "[SYNTHETIC direct hint, not Verify] Em chọn phép tính nào trước?"
                else:
                    step = "solve"
                    text = f"[SYNTHETIC {tier} solution] Đáp án: FIXTURE_ONLY"
                with owner._lock:
                    owner.calls.append({"tier": tier, "step": step})
                return dict(text=text, input_tokens=None, output_tokens=None,
                            thinking_tokens=None, cost_usd=None, latency_s=None, error=None)

        return Client()


class _IsolatedPipelines:
    """Example-only forced-request isolation, without changing production code.

    Production forced calls bypass reads but can populate the auto cache. Use a
    second real pipeline with caching disabled so comparison cannot poison auto.
    Forced calls deliberately never replay, even if repeated with the same tier.
    """

    def __init__(self, auto, forced):
        self.auto, self.forced, self.store = auto, forced, auto.store

    def answer(self, question, *, mode="full", force_tier=None):
        pipeline = self.auto if force_tier is None else self.forced
        return pipeline.answer(question, mode=mode, force_tier=force_tier)


@contextmanager
def create_offline_demo(*, verify_passes=True):
    """Yield a real ProxyDemoClient; serialize transport for parallel comparison.

    The returned client is usable only inside this context. HTTP clients, app
    lifespan, asyncio runner and owned SQLite memory store are always closed.
    """
    import httpx
    from demo.app import ProxyDemoClient
    from proxy.app import create_app
    from proxy.pipeline import ProxyPipeline
    from proxy.store import RequestStore
    from src.cache import SemanticCache
    from examples.offline_proxy import SyntheticRouter

    generation = SyntheticGeneration(verify_passes=verify_passes)
    with RequestStore(":memory:") as store, closing(asyncio.new_event_loop()) as runner:
        def pipeline(cache_enabled):
            return ProxyPipeline(
                router=SyntheticRouter(), client_factory=generation.client,
                cache=SemanticCache(encoder=None), store=store,
                enable_cache=cache_enabled, pro_chain_config="C2-mix",
            )

        pipelines = _IsolatedPipelines(pipeline(True), pipeline(False))
        app = create_app(pipeline=pipelines, store=store)
        lifespan = app.router.lifespan_context(app)
        lock = Lock()
        closed = False

        async def request(method, path, payload):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://offline.invalid") as http:
                response = await http.request(method, path, json=payload)
                response.raise_for_status()
                return response.json()

        def transport(method, path, payload):
            with lock:
                if closed:
                    raise RuntimeError("Offline demo context is closed")
                return runner.run_until_complete(request(method, path, payload))

        runner.run_until_complete(lifespan.__aenter__())
        try:
            client = ProxyDemoClient(base_url="http://offline.invalid", transport=transport)
            client.synthetic_generation = generation
            client.offline_app = app
            client.offline_pipelines = pipelines
            yield client
        finally:
            with lock:
                closed = True
                try:
                    runner.run_until_complete(lifespan.__aexit__(None, None, None))
                finally:
                    runner.run_until_complete(runner.shutdown_asyncgens())
                    runner.run_until_complete(runner.shutdown_default_executor())


def main():
    import json

    with create_offline_demo() as client:
        question = "Tính 2 + 3 × 4."
        result = {
            "notice": "SYNTHETIC; latency is in-process overhead, NOT a benchmark; prices unknown",
            "ask": client.ask(question),
            "replay": client.ask(question),
            "compare": client.compare_auto_vs_pro(question, mode="hint"),
            "stats": client.get_stats(),
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
