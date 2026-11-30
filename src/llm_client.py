"""Client thống nhất cho các tầng model (Ollama local, Gemini API).

Mọi lần gọi trả về `LLMResponse` gồm text + token + latency + chi phí, để
về sau router/eval chỉ cần đọc log mà không phải gọi lại API.

Ví dụ:
    from src.llm_client import get_client
    r = get_client("flash").generate("1+1 bằng mấy?", system="Trả lời ngắn.")
    print(r.text, r.cost_usd, r.latency_s)
"""
from __future__ import annotations

import os
import random
import threading
import time
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

import requests

from src.config import gemini_api_key, models_cfg, tier_cfg


@dataclass
class LLMResponse:
    tier: str
    model: str
    text: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    latency_s: float = 0.0
    cost_usd: float | None = 0.0
    finish_reason: str | None = None
    error: str | None = None
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


class RateLimiter:
    """Giới hạn số request/phút (thread-safe) bằng khoảng cách tối thiểu giữa 2 lần gọi."""

    def __init__(self, rpm: float | None):
        self.interval = 60.0 / rpm if rpm else 0.0
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        if not self.interval:
            return
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next)
            self._next = start + self.interval
        if start > now:
            time.sleep(start - now)


class BaseClient:
    provider = "base"

    def __init__(self, tier: str):
        self.tier = tier
        self.cfg = tier_cfg(tier)
        self.model = self.cfg["model"]
        gen = models_cfg()["generation"]
        self.temperature = gen.get("temperature", 0.0)
        self.timeout = gen.get("request_timeout_s", 180)
        self.max_retries = gen.get("max_retries", 5)
        self.max_output_tokens = self.cfg.get("max_output_tokens", 1024)
        self.limiter = RateLimiter(self.cfg.get("rpm"))

    # --- tính tiền ---
    def cost(self, input_tokens: int, output_tokens: int, thinking_tokens: int = 0) -> float | None:
        p_in = self.cfg.get("price_in", 0.0)
        p_out = self.cfg.get("price_out", 0.0)
        if p_in is None or p_out is None:
            return None  # chưa biết giá; không được báo là miễn phí
        # thinking tokens được tính giá như output token
        return (input_tokens * p_in + (output_tokens + thinking_tokens) * p_out) / 1e6

    # --- gọi có retry ---
    def generate(self, prompt: str, system: str | None = None, **kw) -> LLMResponse:
        last_err = None
        for attempt in range(self.max_retries + 1):
            self.limiter.wait()
            t0 = time.perf_counter()
            try:
                resp = self._call(prompt, system, **kw)
                resp.latency_s = round(time.perf_counter() - t0, 3)
                resp.cost_usd = (None if resp.extra.get("usage_missing") else
                                 self.cost(resp.input_tokens, resp.output_tokens, resp.thinking_tokens))
                resp.extra["attempts"] = attempt + 1
                return resp
            except Exception as e:  # noqa: BLE001
                last_err = e
                if not self._retryable(e) or attempt == self.max_retries:
                    break
                sleep = min(60, 2 ** attempt) + random.random()
                print(f"[{self.tier}] lỗi tạm thời ({e.__class__.__name__}: {str(e)[:120]}), thử lại sau {sleep:.1f}s")
                time.sleep(sleep)
        return LLMResponse(tier=self.tier, model=self.model,
                           error=f"{last_err.__class__.__name__}: {last_err}", cost_usd=None,
                           extra={"attempts": attempt + 1, "usage_missing": True})

    def _retryable(self, e: Exception) -> bool:
        return True

    def _call(self, prompt: str, system: str | None, **kw) -> LLMResponse:
        raise NotImplementedError


class OllamaClient(BaseClient):
    provider = "ollama"

    def __init__(self, tier: str):
        super().__init__(tier)
        self.host = models_cfg().get("ollama", {}).get("host", "http://localhost:11434").rstrip("/")

    def _retryable(self, e: Exception) -> bool:
        # model chưa pull / sai tên -> không retry
        return not (isinstance(e, requests.HTTPError) and e.response is not None
                    and e.response.status_code == 404)

    def _call(self, prompt, system, **kw):
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": kw.get("temperature", self.temperature),
                "num_predict": kw.get("max_output_tokens", self.max_output_tokens),
            },
        }
        r = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
        r.raise_for_status()
        j = r.json()
        return LLMResponse(
            tier=self.tier, model=self.model,
            text=j.get("message", {}).get("content", ""),
            input_tokens=j.get("prompt_eval_count", 0) or 0,
            output_tokens=j.get("eval_count", 0) or 0,
            finish_reason=j.get("done_reason"),
            extra={"server_total_s": round(j.get("total_duration", 0) / 1e9, 3)},
        )


class GeminiClient(BaseClient):
    provider = "gemini"
    _client = None
    _client_lock = threading.Lock()

    @classmethod
    def sdk(cls):
        with cls._client_lock:
            if cls._client is None:
                from google import genai
                key = gemini_api_key()
                if not key:
                    raise RuntimeError("Thiếu GEMINI_API_KEY trong file .env")
                cls._client = genai.Client(api_key=key)
            return cls._client

    def _retryable(self, e: Exception) -> bool:
        if isinstance(e, (RuntimeError, ImportError, ValueError, TypeError)):
            return False  # lỗi cấu hình (thiếu key, sai tham số) -> không thử lại
        code = getattr(e, "code", None)
        if code is None:
            return True  # lỗi mạng/timeout
        return code in (408, 429, 500, 502, 503, 504)

    def _call(self, prompt, system, **kw):
        from google.genai import types

        cfg = dict(
            temperature=kw.get("temperature", self.temperature),
            max_output_tokens=kw.get("max_output_tokens", self.max_output_tokens),
            http_options=types.HttpOptions(timeout=int(self.timeout * 1000)),
        )
        if system:
            cfg["system_instruction"] = system
        budget = kw.get("thinking_budget", self.cfg.get("thinking_budget"))
        level = kw.get("thinking_level", self.cfg.get("thinking_level"))
        if level is not None:
            cfg["thinking_config"] = types.ThinkingConfig(thinking_level=level)
        elif budget is not None:
            cfg["thinking_config"] = types.ThinkingConfig(thinking_budget=budget)

        resp = self.sdk().models.generate_content(
            model=self.model, contents=prompt, config=types.GenerateContentConfig(**cfg)
        )
        u = resp.usage_metadata
        finish = None
        if resp.candidates:
            fr = resp.candidates[0].finish_reason
            finish = getattr(fr, "name", None) or (str(fr) if fr else None)
        return LLMResponse(
            tier=self.tier, model=self.model,
            text=resp.text or "",
            input_tokens=(u.prompt_token_count or 0) if u else 0,
            output_tokens=(u.candidates_token_count or 0) if u else 0,
            thinking_tokens=(getattr(u, "thoughts_token_count", 0) or 0) if u else 0,
            finish_reason=finish,
            extra={"usage_missing": u is None, "model_version": getattr(resp, "model_version", None)},
        )


class ResponsesClient(BaseClient):
    """Provider tương thích Responses API; chỉ đọc key riêng từ môi trường.

    Không đọc token đăng nhập nội bộ của Codex/ChatGPT. Endpoint phải được
    cấu hình rõ và không theo redirect khi gửi bearer token.
    """
    provider = "openai_compatible"

    def __init__(self, tier: str):
        super().__init__(tier)
        self.model = os.getenv(self.cfg.get("model_env", "OPENAI_COMPATIBLE_MODEL")) or self.model

    def _retryable(self, error: Exception) -> bool:
        if isinstance(error, requests.HTTPError) and error.response is not None:
            return error.response.status_code in (408, 429, 500, 502, 503, 504)
        return isinstance(error, (requests.ConnectionError, requests.Timeout))

    def _call(self, prompt, system, **kw):
        key_name = self.cfg.get("api_key_env", "OPENAI_COMPATIBLE_API_KEY")
        base_name = self.cfg.get("base_url_env", "OPENAI_COMPATIBLE_BASE_URL")
        key, base = os.getenv(key_name), os.getenv(base_name, "").rstrip("/")
        if not key:
            raise RuntimeError(f"Thiếu {key_name} trong .env")
        address = urlsplit(base)
        if (address.scheme != "https" or not address.hostname or address.username
                or address.password or address.query or address.fragment):
            raise ValueError(f"{base_name} cần là HTTPS endpoint rõ ràng, không chứa credential/query")
        payload = {"model": self.model, "input": prompt, "store": False,
                   "max_output_tokens": kw.get("max_output_tokens", self.max_output_tokens)}
        if system:
            payload["instructions"] = system
        # Một số reasoning model không nhận temperature; chỉ gửi khi provider xác nhận hỗ trợ.
        if self.cfg.get("supports_temperature", False):
            payload["temperature"] = kw.get("temperature", self.temperature)
        response = requests.post(base + "/responses", json=payload,
                                 headers={"Authorization": "Bearer " + key},
                                 timeout=self.timeout, allow_redirects=False)
        if 300 <= response.status_code < 400:
            raise RuntimeError("Provider trả redirect; dừng để giữ token ở đúng endpoint")
        response.raise_for_status()
        data = response.json()
        if data.get("error") or data.get("status") in {"failed", "cancelled"}:
            raise RuntimeError("Provider báo generation thất bại; không ghi nội dung lỗi/credential vào log")
        text = data.get("output_text")
        if not isinstance(text, str):
            text = "\n".join(part["text"] for item in data.get("output", [])
                             if item.get("type") == "message"
                             for part in item.get("content", [])
                             if part.get("type") == "output_text" and isinstance(part.get("text"), str))
        usage = data.get("usage") or {}
        total_output = int(usage.get("output_tokens", 0) or 0)
        thinking = int((usage.get("output_tokens_details") or {}).get("reasoning_tokens", 0) or 0)
        if thinking < 0 or total_output < thinking:
            raise ValueError("Provider trả usage không nhất quán")
        return LLMResponse(
            tier=self.tier, model=data.get("model") or self.model, text=text,
            input_tokens=int(usage.get("input_tokens", 0) or 0),
            output_tokens=total_output - thinking, thinking_tokens=thinking,
            finish_reason=data.get("status"),
            extra={"usage_missing": not {"input_tokens", "output_tokens"}.issubset(usage),
                   "total_output_tokens": total_output, "requested_model": self.model,
                   "store_requested": False},
        )


_PROVIDERS = {"ollama": OllamaClient, "gemini": GeminiClient, "openai_compatible": ResponsesClient}
_cache: dict[str, BaseClient] = {}


def get_client(tier: str) -> BaseClient:
    """Lấy client (dùng chung, có rate limiter riêng) cho một tầng trong models.yaml."""
    if tier not in _cache:
        provider = tier_cfg(tier)["provider"]
        _cache[tier] = _PROVIDERS[provider](tier)
    return _cache[tier]
