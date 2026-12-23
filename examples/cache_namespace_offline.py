"""In-process, synthetic cache namespace matrix. Run with python -m examples.cache_namespace_offline."""
from __future__ import annotations

import json
from hashlib import sha256
from typing import Any

from proxy.pipeline import ProxyPipeline
from proxy.store import RequestStore
from src.cache import SemanticCache

QUESTION = "12 + 35"


def deterministic_encoder(text: str) -> list[float]:
    """Stable placeholder only; this is NOT a semantic embedding model."""
    return [float(byte) for byte in sha256(text.encode("utf-8")).digest()]


class FakeRouter:
    def __init__(self) -> None:
        self.calls: list[tuple[list[str], float]] = []

    def route(self, questions: list[str], threshold: float) -> list[int]:
        self.calls.append((list(questions), threshold))
        return [0] * len(questions)


class FakeClients:
    """Scripted valid chain replies; telemetry is fabricated, not provider pricing."""

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []
        self.factory_calls: list[str] = []
        self.script: list[tuple[str, str]] = []

    def prepare(self, mode: str, tier: str) -> None:
        if self.script:
            raise AssertionError("Previous chain did not consume its script")
        marker = f"[SYNTHETIC {mode} {tier} generation={len(self.calls) + 1}]"
        if mode == "hint" and tier == "pro":
            self.script = [
                ("flash", '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính tổng"]}'),
                ("pro", "Đáp án: 47"),
                ("flash", '{"hop_le":true}'),
                ("pro", marker + " Em thử cộng hàng đơn vị trước nhé?"),
            ]
        else:
            text = " Em thử cộng hàng đơn vị trước nhé?" if mode == "hint" else " Đáp án: 47"
            self.script = [(tier, marker + text)]

    def __call__(self, tier: str) -> Any:
        self.factory_calls.append(tier)
        owner = self

        class Client:
            def generate(self, prompt: str) -> dict[str, Any]:
                if not owner.script:
                    raise AssertionError("Unexpected model generation")
                expected_tier, text = owner.script.pop(0)
                if tier != expected_tier:
                    raise AssertionError(f"Expected tier {expected_tier}, got {tier}")
                owner.calls.append({"tier": tier, "prompt": prompt})
                return {
                    "text": text, "error": None, "input_tokens": 10,
                    "output_tokens": 4, "thinking_tokens": 1,
                    "cost_usd": 0.01, "latency_s": 0.001,
                }

        return Client()


class RecordingStore(RequestStore):
    def __init__(self, db_path: str) -> None:
        super().__init__(db_path)
        self.records: list[dict[str, Any]] = []

    def log_request(self, **kwargs: Any) -> int:
        request_id = super().log_request(**kwargs)
        self.records.append(dict(kwargs))
        return request_id


def run_matrix(*, db_path: str = ":memory:", mode_order: tuple[str, str] = ("full", "hint")) -> dict[str, Any]:
    """Use a fresh store (or a new SQLite path); no server, default factory or network."""
    if sorted(mode_order) != ["full", "hint"]:
        raise ValueError("mode_order must contain full and hint once each")
    router, clients = FakeRouter(), FakeClients()
    rows: list[dict[str, Any]] = []
    with RecordingStore(db_path) as store:
        pipeline = ProxyPipeline(
            router=router, client_factory=clients,
            cache=SemanticCache(encoder=deterministic_encoder), store=store,
            pro_chain_config="C1", enable_cache=True,
        )

        def request(label: str, mode: str, force_tier: str | None = None, *, cold: bool = False) -> None:
            before_model, before_router = len(clients.calls), len(router.calls)
            if cold or force_tier is not None:
                clients.prepare(mode, force_tier or "local")
            result = pipeline.answer(QUESTION, mode=mode, force_tier=force_tier)
            if clients.script:
                raise AssertionError("Chain left unused scripted replies")
            rows.append({
                "label": label, "force_tier": force_tier, **result,
                "model_calls_delta": len(clients.calls) - before_model,
                "router_calls_delta": len(router.calls) - before_router,
                "model_calls_total": len(clients.calls), "router_calls_total": len(router.calls),
            })

        for mode in mode_order:
            request("auto_cold", mode, cold=True)
            request("auto_repeat", mode)
        for mode in mode_order:
            for tier in ("local", "flash", "pro"):
                request("forced", mode, tier)
                request("auto_after_force", mode)
        return {
            "synthetic": True, "provider_price_usd": None,
            "rows": rows, "records": store.records, "stats": store.get_stats(),
            "model_calls": clients.calls, "factory_calls": clients.factory_calls,
            "router_calls": router.calls,
        }


if __name__ == "__main__":
    print(json.dumps(run_matrix(), ensure_ascii=False, indent=2))
