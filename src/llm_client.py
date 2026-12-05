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
import json
import random
import threading
import time
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

import requests

from src.config import gemini_api_key, models_cfg, models_config_path, tier_cfg
from src.run_limits import RunLimitExceeded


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

    def wait(self, max_wait_s: float | None = None) -> None:
        if not self.interval:
            return
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next)
            if max_wait_s is not None and start - now >= max_wait_s:
                raise RunLimitExceeded("deadline_before_rate_limit")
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

    def validate_model(self):
        """Provider hook to reject known model substitutions before any request."""

    def validate_generation_config(self, options):
        """Provider hook to validate effective generation options before network."""

    def _count_input_tokens(self, prompt, system, timeout):
        raise ValueError("USD-bounded runs require native input-token counting for this provider")

    def _prepare_input_reservation(self, prompt, system, timeout, limits):
        self.limiter.wait(max_wait_s=limits.remaining_seconds())
        limits.reserve()  # Native token-count HTTP attempt.
        return self._count_input_tokens(prompt, system, timeout)

    def _safe_error(self, error):
        text = str(error)
        names = {"GEMINI_API_KEY", "GOOGLE_API_KEY", self.cfg.get("api_key_env", "OPENAI_COMPATIBLE_API_KEY")}
        for name in names:
            key = os.getenv(name)
            if key:
                text = text.replace(key, "[redacted]")
        return f"{error.__class__.__name__}: {text}"

    # --- gọi có retry; latency includes rate limiting, counting and backoff ---
    def generate(self, prompt: str, system: str | None = None, *, limits=None,
                 max_retries=None, request_timeout_s=None, **kw) -> LLMResponse:
        retries = self.max_retries if max_retries is None else max_retries
        cap = kw.get("max_output_tokens", self.max_output_tokens)
        timeout = self.timeout if request_timeout_s is None else request_timeout_s
        if not isinstance(retries, int) or retries < 0 or not isinstance(cap, int) or cap < 1:
            raise ValueError("Retry/output limits are invalid")
        import math
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Request timeout must be finite and positive")
        started = time.perf_counter()
        last_err, attempts, attempt_latency, input_tokens = None, 0, None, None
        try:
            self.validate_model()
            self.validate_generation_config(kw)
            if limits:
                limits.check()
                # Explicit price values are required by the CLI; unknown prices fail closed.
                if self.cost(0, cap) is None:
                    raise ValueError("Unknown price: cannot reserve a USD-bounded request")
                if self.provider != "ollama":
                    input_tokens = self._prepare_input_reservation(
                        prompt, system, min(timeout, limits.remaining_seconds()), limits)
                    if not isinstance(input_tokens, int) or input_tokens < 0:
                        raise ValueError("Invalid native input-token count")
            for attempt in range(retries + 1):
                if limits:
                    limits.check()
                self.limiter.wait(max_wait_s=limits.remaining_seconds() if limits else None)
                reserve_cost = self.cost(input_tokens or 0, cap)
                if limits:
                    limits.reserve(output_tokens=cap, cost_usd=reserve_cost)
                attempts += 1
                t0 = time.perf_counter()
                try:
                    resp = self._call(prompt, system, **kw,
                                      _request_timeout_s=min(timeout, limits.remaining_seconds()) if limits else timeout)
                    if input_tokens is not None and resp.input_tokens > input_tokens:
                        raise ValueError("Provider input usage exceeded its reservation bound")
                    attempt_latency = round(time.perf_counter() - t0, 3)
                    resp.cost_usd = (None if resp.extra.get("usage_missing") else
                                     self.cost(resp.input_tokens, resp.output_tokens, resp.thinking_tokens))
                    if limits:
                        limits.record(resp.cost_usd, reserved_cost_usd=reserve_cost,
                                      output_tokens=resp.output_tokens + resp.thinking_tokens,
                                      output_cap=cap)
                    resp.extra["successful_attempt_cost_usd"] = resp.cost_usd
                    resp.extra["usage_scope"] = "successful_attempt_only"
                    if attempts > 1:
                        # A timeout/retry may have incurred provider charges we cannot observe.
                        resp.cost_usd = None
                        resp.extra["prior_attempt_usage_unknown"] = True
                    resp.latency_s = round(time.perf_counter() - started, 3)
                    resp.extra.update(attempts=attempts, attempt_latency_s=attempt_latency,
                                      latency_scope="generate_end_to_end_including_limiter_counting_retries")
                    return resp
                except Exception as error:
                    last_err = error
                    attempt_latency = round(time.perf_counter() - t0, 3)
                    if limits:
                        limits.record(None, reserved_cost_usd=reserve_cost)
                    if not self._retryable(error) or attempt == retries:
                        break
                    delay = min(60, 2 ** attempt) + random.random()
                    print(f"[{self.tier}] temporary {error.__class__.__name__}; retry in {delay:.1f}s")
                    if limits:
                        limits.sleep(delay)
                    else:
                        time.sleep(delay)
        except Exception as error:
            last_err = error
        return LLMResponse(tier=self.tier, model=self.model,
                           latency_s=round(time.perf_counter() - started, 3),
                           error=self._safe_error(last_err), cost_usd=None,
                           extra={"attempts": attempts, "usage_missing": True,
                                  "attempt_latency_s": attempt_latency,
                                  "latency_scope": "generate_end_to_end_including_limiter_counting_retries"})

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
        r = requests.post(f"{self.host}/api/chat", json=payload,
                          timeout=kw.get("_request_timeout_s", self.timeout), allow_redirects=False)
        r.raise_for_status()
        j = r.json()
        return LLMResponse(
            tier=self.tier, model=self.model,
            text=j.get("message", {}).get("content", ""),
            input_tokens=j.get("prompt_eval_count", 0) or 0,
            output_tokens=j.get("eval_count", 0) or 0,
            finish_reason=j.get("done_reason"),
            extra={"server_total_s": round(j.get("total_duration", 0) / 1e9, 3),
                   "usage_missing": not {"prompt_eval_count", "eval_count"}.issubset(j)},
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
                from google.genai import types
                key = gemini_api_key()
                if not key:
                    raise RuntimeError("Thiếu GEMINI_API_KEY trong file .env")
                cls._client = genai.Client(api_key=key, http_options=types.HttpOptions(
                    retry_options=types.HttpRetryOptions(attempts=1),
                    client_args={"follow_redirects": False}))
            return cls._client

    def validate_model(self):
        replacements = {"gemini-2.5-pro": "gemini-3.8-flash",
                        "gemini-2.5-flash": "gemini-3.5-flash-lite"}
        if self.model.removeprefix("models/") in replacements:
            raise ValueError("Model identity blocked: Google auto-routes this alias since 2026-12-01; "
                             "select and price the intended model explicitly before inference")

    def _thinking_config(self, kw):
        """Validate effective config (including overrides) before counting/network."""
        budget = kw.get("thinking_budget", self.cfg.get("thinking_budget"))
        level = kw.get("thinking_level", self.cfg.get("thinking_level"))
        if budget is not None and level is not None:
            raise ValueError("Set only one of thinking_budget or thinking_level")
        model = self.model.removeprefix("models/")
        if model.startswith("gemini-3") and budget is not None:
            raise ValueError("Gemini 3 migration requires thinking_level, not thinking_budget")
        allowed = {"gemini-3.5-flash-lite": {"minimal", "low", "medium", "high"},
                   "gemini-3.8-flash": {"low", "medium", "high"}}
        if level is not None and model in allowed and level not in allowed[model]:
            raise ValueError(f"Unsupported thinking_level for {model}")
        return budget, level

    def validate_generation_config(self, options):
        # A bad migration config must fail before the native count request, too.
        self._thinking_config(options)

    def _count_input_tokens(self, prompt, system, timeout):
        # google-genai 2.33 rejects CountTokensConfig.system_instruction on the
        # Developer API. REST supports the full request via generateContentRequest.
        import re
        model = self.model.removeprefix("models/")
        if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
            raise ValueError("Invalid Gemini model ID for token counting")
        key = gemini_api_key()
        if not key:
            raise RuntimeError("Thiếu GEMINI_API_KEY trong file .env")
        request = {"model": f"models/{model}",
                   "contents": [{"role": "user", "parts": [{"text": prompt}]}]}
        if system:
            request["systemInstruction"] = {"parts": [{"text": system}]}
        result = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:countTokens",
            json={"generateContentRequest": request}, headers={"x-goog-api-key": key},
            timeout=timeout, allow_redirects=False)
        if 300 <= result.status_code < 400:
            raise RuntimeError("Gemini token count returned redirect; refusing credential forwarding")
        result.raise_for_status()
        count = result.json().get("totalTokens")
        if type(count) is not int or count < 0:
            raise ValueError("Invalid native input-token count")
        return count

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
            max_output_tokens=kw.get("max_output_tokens", self.max_output_tokens),
            http_options=types.HttpOptions(
                timeout=max(1, int(kw.get("_request_timeout_s", self.timeout) * 1000)),
                retry_options=types.HttpRetryOptions(attempts=1)),
        )
        if self.cfg.get("supports_temperature", True):
            cfg["temperature"] = kw.get("temperature", self.temperature)
        if system:
            cfg["system_instruction"] = system
        budget, level = self._thinking_config(kw)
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

    def _connection(self):
        key_name = self.cfg.get("api_key_env", "OPENAI_COMPATIBLE_API_KEY")
        base_name = self.cfg.get("base_url_env", "OPENAI_COMPATIBLE_BASE_URL")
        key, base = os.getenv(key_name), os.getenv(base_name, "").rstrip("/")
        if not key:
            raise RuntimeError(f"Thiếu {key_name} trong .env")
        address = urlsplit(base)
        if (address.scheme != "https" or not address.hostname or address.username
                or address.password or address.query or address.fragment):
            raise ValueError(f"{base_name} cần là HTTPS endpoint rõ ràng, không chứa credential/query")
        return base, key

    def _provider_options(self):
        return {}

    def _request_headers(self, key):
        headers = {"Authorization": "Bearer " + key}
        name = self.cfg.get("headers_env")
        extra = json.loads(os.getenv(name) or "{}") if name else {}
        if (not isinstance(extra, dict) or any(
                not isinstance(k, str) or not isinstance(v, str)
                or k.lower() in {"authorization", "cookie", "host", "x-api-key"}
                or "\r" in k + v or "\n" in k + v for k, v in extra.items())):
            raise ValueError("Invalid provider headers; cannot override credential/host headers")
        headers.update(extra)
        return headers

    def _call(self, prompt, system, **kw):
        base, key = self._connection()
        payload = {"model": self.model, "input": prompt, "store": False,
                   "max_output_tokens": kw.get("max_output_tokens", self.max_output_tokens)}
        payload.update(self._provider_options())
        if system:
            payload["instructions"] = system
        # Một số reasoning model không nhận temperature; chỉ gửi khi provider xác nhận hỗ trợ.
        if self.cfg.get("supports_temperature", False):
            payload["temperature"] = kw.get("temperature", self.temperature)
        response = requests.post(base + "/responses", json=payload,
                                 headers=self._request_headers(key),
                                 timeout=kw.get("_request_timeout_s", self.timeout), allow_redirects=False)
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


class GroqClient(ResponsesClient):
    """Pinned Groq route; reserve the entire verified context as an input upper bound.

    This is deliberately conservative, never an exact tokenizer count. The live
    model metadata GET consumes one request slot; actual usage remains native.
    Public list prices bound admission even for the currently verified Free plan.
    """
    provider = "groq"

    def __init__(self, tier):
        BaseClient.__init__(self, tier)  # Never inherit the unrelated GPT model env.

    def _connection(self):
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise RuntimeError("Thiếu GROQ_API_KEY trong .env")
        return "https://api.groq.com/openai/v1", key

    def validate_model(self):
        if self.model not in {"openai/gpt-oss-20b", "openai/gpt-oss-120b"}:
            raise ValueError("Groq profile requires a reviewed, pinned GPT-OSS model")

    def _prepare_input_reservation(self, prompt, system, timeout, limits):
        base, key = self._connection()
        limits.reserve()
        response = requests.get(base + "/models",
                                headers={"Authorization": "Bearer " + key},
                                timeout=timeout, allow_redirects=False)
        if response.status_code != 200:
            raise RuntimeError(f"Groq metadata HTTP {response.status_code}; no generation")
        models = [m for m in response.json().get("data", []) if m.get("id") == self.model]
        if len(models) != 1:
            raise ValueError("Groq model missing/ambiguous in live catalog")
        data = models[0]
        bound = data.get("context_window")
        if (data.get("id") != self.model or data.get("active") is not True
                or type(bound) is not int or not 1 <= bound <= 1_000_000):
            raise ValueError("Invalid/drifted Groq model metadata")
        self._reserved_context = bound
        return bound

    def _call(self, prompt, system, **kw):
        result = super()._call(prompt, system, **kw)
        if result.model != self.model:
            raise ValueError("Groq returned a different model; no silent model fallback")
        result.extra.update(input_reservation_strategy="verified_context_window_upper_bound",
                            input_reservation_tokens=getattr(self, "_reserved_context", None),
                            cost_basis="public_list_price_estimate_not_billed",
                            billed_cost_usd=None)
        return result


class OpenRouterFreeClient(ResponsesClient):
    """Only a pinned :free model, live zero-price metadata and zero-price routing."""
    provider = "openrouter_free"

    def __init__(self, tier):
        BaseClient.__init__(self, tier)

    def _connection(self):
        key = os.getenv("OPENROUTER_API_KEY")
        if not key:
            raise RuntimeError("Thiếu OPENROUTER_API_KEY trong .env")
        return "https://openrouter.ai/api/v1", key

    def validate_model(self):
        if (not self.model.endswith(":free") or self.model.count("/") != 1
                or self.cfg.get("price_in") != 0 or self.cfg.get("price_out") != 0):
            raise ValueError("Free route requires a pinned :free model and explicit zero prices")

    def _provider_options(self):
        return {"provider": {"max_price": {"prompt": 0, "completion": 0, "request": 0}}}

    def _prepare_input_reservation(self, prompt, system, timeout, limits):
        base, key = self._connection()
        limits.reserve()
        response = requests.get(base + "/models", headers={"Authorization": "Bearer " + key},
                                timeout=timeout, allow_redirects=False)
        if response.status_code != 200:
            raise RuntimeError(f"OpenRouter catalog HTTP {response.status_code}; no generation")
        matches = [m for m in response.json().get("data", []) if m.get("id") == self.model]
        if len(matches) != 1:
            raise ValueError("Pinned free model missing/ambiguous in live catalog")
        pricing = matches[0].get("pricing") or {}
        if any(name not in pricing or float(pricing[name]) != 0 for name in ("prompt", "completion")):
            raise ValueError("Free model price changed; no generation")
        bound = matches[0].get("context_length")
        if type(bound) is not int or not 1 <= bound <= 10_000_000:
            raise ValueError("Free model needs a verified input context bound")
        return bound

    def _call(self, prompt, system, **kw):
        result = super()._call(prompt, system, **kw)
        if result.model != self.model:
            raise ValueError("Free route returned a different model")
        result.extra.update(input_reservation_strategy="verified_zero_price_no_input_charge",
                            cost_basis="verified_zero_price_route")
        return result


_PROVIDERS = {"ollama": OllamaClient, "gemini": GeminiClient, "openai_compatible": ResponsesClient,
              "groq": GroqClient, "openrouter_free": OpenRouterFreeClient}
_cache: dict[tuple[str, str], BaseClient] = {}


def get_client(tier: str) -> BaseClient:
    """Lấy client (dùng chung, có rate limiter riêng) cho một tầng trong models.yaml."""
    key = (str(models_config_path()), tier)
    if key not in _cache:
        provider = tier_cfg(tier)["provider"]
        _cache[key] = _PROVIDERS[provider](tier)
    return _cache[key]
