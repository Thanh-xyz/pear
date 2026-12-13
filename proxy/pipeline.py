"""Route a math question, execute the selected tiers and log one request."""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
from numbers import Integral
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Any, Callable

from src.cache import SemanticCache
from src.chains import chain
from src.routers.base import ConstantRouter, validate_threshold

from .store import RequestStore

TIER_NAMES = ("local", "flash", "pro")
VALID_MODES = ("full", "hint")

_HINT_PROMPT = (
    "Bạn là gia sư Toán tiếng Việt. Chỉ gợi ý bước đầu tiên và đặt một câu hỏi "
    "để học sinh tự làm tiếp. Giữ nguyên ký hiệu LaTeX. Không trình bày lời giải "
    "đầy đủ và không tiết lộ đáp án cuối cùng.\n\nĐề bài:\n{question}"
)


def question_sha256(question: str) -> str:
    return sha256(question.encode("utf-8")).hexdigest()


class _ProxyClient:
    """Normalize missing usage before the chain discards provider metadata."""

    def __init__(self, client: Any) -> None:
        self.client = client

    def generate(self, prompt: str) -> Any:
        response = self.client.generate(prompt)
        extra = chain._read_attr(response, "extra") or {}
        if not (extra.get("usage_missing") or extra.get("prior_attempt_usage_unknown")):
            return response
        # LLMResponse defaults missing token counts to zero. A retry can also
        # leave total cost unknown even with usage for the successful attempt.
        fields = ("text", "error", "latency_s")
        if not extra.get("usage_missing"):
            fields += ("input_tokens", "output_tokens", "thinking_tokens")
        return {name: chain._read_attr(response, name) for name in fields}


class ProxyPipeline:
    def __init__(
        self,
        *,
        router: Any | None = None,
        threshold: float = 0.5,
        cache: SemanticCache | None = None,
        store: RequestStore | None = None,
        client_factory: Callable[[str], Any] | None = None,
        cascade_check: Callable[[str, str, str], bool] | None = None,
        pro_chain_config: str = "C2-mix",
        enable_cache: bool = True,
        router_model_path: str | Path | None = None,
    ) -> None:
        self.threshold = validate_threshold(threshold)
        if pro_chain_config not in chain.CHAIN_CONFIGS:
            raise ValueError(f"pro_chain_config must be one of {chain.CHAIN_CONFIGS}")
        self.pro_chain_config = pro_chain_config
        if router is None and router_model_path is not None:
            import joblib

            router = joblib.load(router_model_path)
        self.router = router if router is not None else ConstantRouter(2)
        self.store = store
        self.client_factory = client_factory if client_factory is not None else chain._default_client_factory
        self.cascade_check = cascade_check
        self.enable_cache = enable_cache
        if cache is None:
            cache = SemanticCache(require_same_numbers=True)
        elif not cache.require_same_numbers:
            raise ValueError(
                "ProxyPipeline requires a math-safe SemanticCache with require_same_numbers=True"
            )
        self._caches = {
            "full": cache,
            "hint": SemanticCache(
                threshold=cache.threshold,
                require_same_numbers=True,
                encoder=cache.encoder,
            ),
        }
        # FastAPI can share this pipeline between concurrent requests.
        self._cache_lock = Lock()

    def _client(self, tier: str) -> _ProxyClient:
        return _ProxyClient(self.client_factory(tier))

    def _route(self, question: str, force_tier: str | None) -> tuple[str, str, float]:
        if force_tier is not None:
            return force_tier, f"forced:{force_tier}", 0.0
        started = perf_counter()
        index, = self.router.route([question], self.threshold)
        router_ms = (perf_counter() - started) * 1000.0
        if isinstance(index, bool) or not isinstance(index, Integral) or index not in (0, 1, 2):
            raise ValueError("Router must return tier index 0, 1 or 2")
        reason = f"router:{type(self.router).__name__}@tau={self.threshold}"
        return TIER_NAMES[index], reason, router_ms

    def _execute(
        self, question: str, mode: str, tier: str, reason: str
    ) -> tuple[str, str, str, list[chain.StepTrace]]:
        steps = []
        while tier != "pro":
            template = _HINT_PROMPT if mode == "hint" else chain._COT_PROMPT
            step = chain._invoke_step(
                self._client, tier, "hint" if mode == "hint" else "solve_cot",
                template.replace("{question}", question),
            )
            steps.append(step)
            if (step.error is not None or self.cascade_check is None
                    or self.cascade_check(question, step.text, tier)):
                return step.text, tier, reason, steps
            next_tier = "flash" if tier == "local" else "pro"
            reason += f"|cascade:{tier}->{next_tier}"
            tier = next_tier

        result = chain.run_chain(
            question,
            config="C3-mix" if mode == "hint" else self.pro_chain_config,
            solve_tier="pro",
            aux_tier="flash",
            tutor_mode=mode,
            client_factory=self._client,
        )
        steps.extend(result.traces)
        return result.final_text, tier, reason, steps

    def answer(
        self,
        question: str,
        *,
        mode: str = "full",
        force_tier: str | None = None,
        embedding: Any | None = None,
    ) -> dict[str, Any]:
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        if mode not in VALID_MODES:
            raise ValueError(f"mode must be one of {VALID_MODES}")
        if force_tier is not None and force_tier not in TIER_NAMES:
            raise ValueError(f"force_tier must be None or one of {TIER_NAMES}")

        started = perf_counter()
        cache = self._caches[mode]
        hit = None
        if self.enable_cache and force_tier is None:
            with self._cache_lock:
                hit = cache.get(question, embedding=embedding)

        if hit is not None and hit.hit and hit.entry is not None:
            cached = True
            answer, tier = hit.entry.answer, hit.entry.tier
            reason = f"cache_hit:{hit.match_type}"
            router_ms = cost = 0.0
            tokens_in = tokens_out = thinking_tokens = 0
            error = None
            trace = [{"step": "cache_hit", "match_type": hit.match_type, "similarity": hit.similarity}]
        else:
            cached = False
            tier, reason, router_ms = self._route(question, force_tier)
            answer, tier, reason, steps = self._execute(question, mode, tier, reason)
            # Sum each actual call once, including retries and all earlier tiers.
            tokens_in = chain._sum_optional([s.input_tokens for s in steps])
            tokens_out = chain._sum_optional([s.output_tokens for s in steps])
            thinking_tokens = chain._sum_optional([s.thinking_tokens for s in steps])
            cost = chain._sum_optional([s.cost_usd for s in steps])
            error = next((s.error for s in steps if s.error is not None), None)
            trace = [asdict(s) for s in steps]
            if self.enable_cache and error is None and answer.strip():
                with self._cache_lock:
                    cache.put(question, answer, tier, embedding=embedding)

        telemetry = {
            "tier": tier,
            "route_reason": reason,
            "cached": cached,
            "latency_ms": (perf_counter() - started) * 1000.0,
            "router_ms": router_ms,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "thinking_tokens": thinking_tokens,
            "mode": mode,
            "error": error,
        }
        if self.store is not None:
            self.store.log_request(question_hash=question_sha256(question), cost=cost, **telemetry)
        return {"answer": answer, "cost_usd": cost, "trace": trace, **telemetry}
