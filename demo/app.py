"""Vietnamese math tutor demo. Run with python demo/app.py against a local proxy."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
import math
import os
import re
from typing import Any
from urllib.parse import urlsplit


_BASE_URL = "http://127.0.0.1:8000"
_MODES = ("full", "hint")
TIER_BADGES = {"local": "Tầng 0 · Local", "flash": "Tầng 1 · Flash", "pro": "Tầng 2 · Pro"}
_MODELS = ("auto", *TIER_BADGES)

DEMO_QUESTIONS = (
    {
        "id": "01", "difficulty": "easy",
        "question": "Tính giá trị của 48 ÷ 6 + 3 × 5.",
        "note": "Thứ tự thực hiện phép tính",
    },
    {
        "id": "02", "difficulty": "easy",
        "question": "Một quyển sách giá 80 000 đồng được giảm giá 15%. Hỏi người mua phải trả bao nhiêu tiền?",
        "note": "Tính giá sau giảm",
    },
    {
        "id": "03", "difficulty": "medium",
        "question": "Giải phương trình √(2x + 3) = x trên tập số thực.",
        "note": "Điều kiện và nghiệm ngoại lai",
    },
    {
        "id": "04", "difficulty": "medium",
        "question": "Một hình chữ nhật có chu vi 34 cm và đường chéo 13 cm. Tính diện tích của hình chữ nhật.",
        "note": "Định lý Pythagore",
    },
    {
        "id": "05", "difficulty": "medium",
        "question": "Hộp có 5 viên bi đỏ và 3 viên bi xanh. Lấy ngẫu nhiên 2 viên không hoàn lại. "
                    "Tính xác suất hai viên khác màu.",
        "note": "Xác suất không hoàn lại",
    },
    {
        "id": "06", "difficulty": "medium",
        "question": "Một cấp số cộng có số hạng thứ 3 bằng 11 và số hạng thứ 8 bằng 31. "
                    "Tính tổng 20 số hạng đầu.",
        "note": "Cấp số cộng",
    },
    {
        "id": "07", "difficulty": "hard",
        "question": "Tìm tất cả các số nguyên dương n sao cho n² + 2n + 12 chia hết cho n + 3.",
        "note": "Chia hết và điều kiện nguyên dương",
    },
    {
        "id": "08", "difficulty": "hard",
        "question": "Có bao nhiêu cách xếp 5 cặp vợ chồng vào một hàng 10 ghế sao cho không ai ngồi cạnh "
                    "vợ hoặc chồng của mình?",
        "note": "Nguyên lý bao hàm và loại trừ",
    },
    {
        "id": "09", "difficulty": "hard",
        "question": "Cho a, b, c là các số thực dương và abc = 1. Chứng minh rằng "
                    "1/(1 + a + ab) + 1/(1 + b + bc) + 1/(1 + c + ca) = 1.",
        "note": "Chứng minh đẳng thức đối xứng vòng",
    },
    {
        "id": "10", "difficulty": "easy",
        "question": "Tính giá trị của 48 ÷ 6 + 3 × 5.",
        "note": "Lặp lại câu 01 với auto và cùng chế độ để minh họa cache hit",
    },
)


def _public_trace_metadata(trace: Any) -> list[dict[str, Any]]:
    """Allow only public scalar telemetry, independent of the transport used.

    Keep this client boundary local: the demo may not be using the HTTP proxy.
    Parsed model output, free-form errors and future fields are not metadata.
    """
    if not isinstance(trace, list):
        return []
    labels = {"step", "tier", "match_type"}
    counts = {"attempt", "input_tokens", "output_tokens", "thinking_tokens"}
    measurements = {"cost_usd", "latency_s", "latency_ms", "similarity"}
    public = []
    for step in trace:
        if not isinstance(step, Mapping):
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
                elif key in measurements and _finite_number(value) is not None:
                    metadata[key] = value
        public.append(metadata)
    return public


def _finite_number(value: Any, *, signed: bool = False) -> int | float | None:
    """Unknown unless a finite built-in JSON number; never coerce strings/bools.

    Measurements are nonnegative; derived Pro-minus-Auto differences may be signed.
    Integers too large for finite float arithmetic/rendering are unknown as well.
    """
    if type(value) not in (int, float):
        return None
    try:
        return value if math.isfinite(value) and (signed or value >= 0) else None
    except OverflowError:
        return None


def _token_count(value: Any) -> int | None:
    """Accept only nonnegative built-in integer counters, without float conversion."""
    return value if type(value) is int and value >= 0 else None


def _validate_question_mode(question: str, mode: str) -> None:
    """Reject invalid request controls before transport or parallel dispatch."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string")
    if not isinstance(mode, str) or mode not in _MODES:
        raise ValueError(f"mode must be one of {_MODES}")


def _validate_base_url(base_url: str) -> str:
    """Validate configuration only; never resolve a host or echo a parser error."""
    error = "Invalid client configuration: base_url must be an absolute HTTP(S) URL with hostname, without credentials, query or fragment"
    if not isinstance(base_url, str) or not base_url:
        raise ValueError(error)
    # urlsplit silently removes some controls; reject them before parsing.
    if any(c.isspace() or ord(c) < 32 or 127 <= ord(c) <= 159 for c in base_url):
        raise ValueError(error)
    if any(c in base_url for c in ("\\", "?", "#")):
        raise ValueError(error)
    try:
        parts = urlsplit(base_url)
        hostname = parts.hostname
        port = parts.port  # Access triggers invalid/range port validation.
        if (parts.scheme.lower() not in ("http", "https") or not hostname
                or parts.username is not None or parts.password is not None
                or parts.netloc.endswith(":")):
            raise ValueError(error)
        # Bracketed IPv6 syntax is validated by urlsplit. For other hosts use
        # IDNA DNS labels, allowing localhost and dotted IPv4 without DNS I/O.
        if ":" not in hostname:
            ascii_host = hostname.encode("idna").decode("ascii").removesuffix(".")
            if len(ascii_host) > 253 or any(
                not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label)
                for label in ascii_host.split(".")
            ):
                raise ValueError(error)
    except (ValueError, UnicodeError):
        raise ValueError(error) from None
    return base_url.rstrip("/")


class ProxyDemoClient:
    """Transport receives (method, path, payload) and may be called concurrently."""

    def __init__(
        self,
        base_url: str = _BASE_URL,
        *,
        transport: Callable[[str, str, dict | None], dict] | None = None,
        timeout_s: float = 120.0,
    ):
        timeout_error = "Invalid client configuration: timeout_s must be a finite positive number"
        if type(timeout_s) not in (int, float):
            raise ValueError(timeout_error)
        try:
            timeout_s = float(timeout_s)
        except (OverflowError, ValueError):
            raise ValueError(timeout_error) from None
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError(timeout_error)
        if transport is not None and not callable(transport):
            raise ValueError("Invalid client configuration: transport must be callable or None")
        self.base_url = _validate_base_url(base_url)
        self.timeout_s = timeout_s
        self._transport = transport if transport is not None else self._http

    def _http(self, method: str, path: str, payload: dict | None) -> dict[str, Any]:
        import httpx

        try:
            response = httpx.request(method, self.base_url + path, json=payload, timeout=self.timeout_s)
            response.raise_for_status()
        except httpx.TimeoutException:
            raise ProxyTimeoutError from None
        except httpx.HTTPError:
            raise RuntimeError("Không thể hoàn tất yêu cầu tới proxy.") from None
        try:
            return response.json()
        except ValueError:
            # Decoder messages may include response data; do not expose their chain.
            raise RuntimeError("Phản hồi từ proxy không phải JSON hợp lệ.") from None


    def ask(self, question: str, *, mode: str = "full", model: str = "auto") -> dict[str, Any]:
        _validate_question_mode(question, mode)
        if not isinstance(model, str) or model not in _MODELS:
            raise ValueError(f"model must be one of {_MODELS}")

        payload = {"model": model, "mode": mode, "messages": [{"role": "user", "content": question}]}
        response = self._transport("POST", "/v1/chat/completions", payload)
        if not isinstance(response, Mapping):
            raise ValueError("Invalid proxy response: expected mapping")
        choices = response.get("choices")
        if (not isinstance(choices, list) or not choices
                or not isinstance(choices[0], Mapping)
                or not isinstance(choices[0].get("message"), Mapping)
                or "content" not in choices[0]["message"]):
            raise ValueError("Missing answer in proxy response")
        message = choices[0]["message"]
        # Legacy responses may omit role, but a declared role must identify
        # assistant output before any content is exposed to the UI.
        if "role" in message and message["role"] != "assistant":
            raise ValueError("Invalid proxy response: message role must be assistant")
        answer = message["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Empty answer in proxy response")

        # Missing/null optional envelopes mean unknown, not an empty malformed
        # container. Validate before .get, unpacking or hint sanitization.
        router = response.get("x_router")
        usage = response.get("usage")
        router = {} if router is None else router
        usage = {} if usage is None else usage
        if not isinstance(router, Mapping):
            raise ValueError("Invalid proxy response: x_router must be a mapping or null")
        if not isinstance(usage, Mapping):
            raise ValueError("Invalid proxy response: usage must be a mapping or null")
        raw_trace = router.get("trace")
        raw_trace = [] if raw_trace is None else raw_trace
        if not isinstance(raw_trace, list) or any(not isinstance(step, Mapping) for step in raw_trace):
            raise ValueError("Invalid proxy response: trace must be a list of mappings or null")
        # Control fields are not truthiness-based telemetry. Missing cached is
        # the historical UI default; explicit null (like any non-bool) is invalid.
        cached = router.get("cached", False)
        if type(cached) is not bool:
            raise ValueError("Invalid proxy response: cached must be a bool")
        # Fall back to response.model only when tier is absent. Explicit null
        # means unknown and suppresses fallback. Validate only the selected value;
        # response.model may be 'auto' or a provider ID when tier is supplied.
        tier = router.get("tier", response.get("model"))
        if tier is not None and (not isinstance(tier, str) or tier not in TIER_BADGES):
            raise ValueError("Invalid proxy response: tier must be local, flash, pro or null")
        # Missing/null response mode inherits the request. Either side can
        # require hint; a valid response cannot downgrade the caller's protection.
        reported_mode = router.get("mode")
        if reported_mode is not None and (not isinstance(reported_mode, str) or reported_mode not in _MODES):
            raise ValueError("Invalid proxy response: mode must be full, hint or null")
        resolved_mode = "hint" if mode == "hint" or reported_mode == "hint" else mode
        if resolved_mode == "hint":
            trace = _public_trace_metadata(raw_trace)
        else:
            trace = raw_trace
        return {
            "answer": answer,
            "usage": {**usage, **{
                key: _token_count(usage.get(key))
                for key in ("prompt_tokens", "completion_tokens", "total_tokens")
            }},
            "tier": tier,
            "route_reason": router.get("route_reason"),
            "cached": cached,
            "cost_usd": _finite_number(router.get("cost_usd")),
            "latency_ms": _finite_number(router.get("latency_ms")),
            "router_ms": _finite_number(router.get("router_ms")),
            "mode": resolved_mode,
            "trace": trace,
        }

    def compare_auto_vs_pro(self, question: str, *, mode: str = "full") -> dict[str, Any]:
        """Run both requests in parallel. Each difference is Pro minus Auto."""
        _validate_question_mode(question, mode)
        with ThreadPoolExecutor(max_workers=2) as pool:
            auto_job = pool.submit(self.ask, question, mode=mode, model="auto")
            pro_job = pool.submit(self.ask, question, mode=mode, model="pro")
            auto, pro = auto_job.result(), pro_job.result()

        saved = pct = latency_diff = None
        if auto["cost_usd"] is not None and pro["cost_usd"] is not None:
            saved = _finite_number(pro["cost_usd"] - auto["cost_usd"], signed=True)
            if saved is not None and pro["cost_usd"] > 0:
                # Divide first: 100 * a large finite saving may overflow needlessly.
                pct = _finite_number((saved / pro["cost_usd"]) * 100, signed=True)
        if auto["latency_ms"] is not None and pro["latency_ms"] is not None:
            latency_diff = _finite_number(pro["latency_ms"] - auto["latency_ms"], signed=True)
        return {
            "auto": auto, "pro": pro, "cost_saved_usd": saved,
            "cost_saved_pct": pct, "latency_diff_ms": latency_diff,
        }

    def get_stats(self) -> dict[str, Any]:
        return self._transport("GET", "/stats", None)

    def get_health(self) -> dict[str, Any]:
        return self._transport("GET", "/health", None)


class ProxyTimeoutError(RuntimeError):
    """Safe timeout signal for UI handling; never carries transport details."""


def _timeout_from_environment() -> float:
    raw_value = os.environ.get("DEMO_TIMEOUT_S", "120")
    try:
        value = float(raw_value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Cấu hình DEMO_TIMEOUT_S không hợp lệ: hãy đặt số giây dương hữu hạn.") from None
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Cấu hình DEMO_TIMEOUT_S không hợp lệ: hãy đặt số giây dương hữu hạn.")
    return value


def _request_error_message(exc: Exception) -> str:
    if isinstance(exc, (ProxyTimeoutError, TimeoutError)):
        return "Yêu cầu tới proxy đã quá thời gian chờ. Hãy tăng DEMO_TIMEOUT_S rồi khởi động lại demo."
    return "Không thể hoàn tất yêu cầu tới proxy. Vui lòng kiểm tra proxy đang chạy rồi thử lại."

def _display(value: Any, template: str = "{}") -> str:
    return "unknown" if value is None else template.format(value)


def _usd(value: float | None) -> str:
    return _display(_finite_number(value, signed=True), "${:.8f}")


def _ms(value: float | None) -> str:
    return _display(_finite_number(value, signed=True), "{:.2f} ms")


def format_tier_badge(tier: str | None, *, cached: bool = False) -> str:
    label = TIER_BADGES.get(tier, "Tầng chưa rõ (unknown)")
    return f"**{label}**" + (" · **Cache hit**" if cached else "")


def format_metrics_markdown(result: dict[str, Any]) -> str:
    usage = result.get("usage")
    usage = usage if isinstance(usage, Mapping) else {}
    return (
        f"**Chi phí** {_usd(_finite_number(result.get('cost_usd')))} "
        f"· **Độ trễ** {_ms(_finite_number(result.get('latency_ms')))} "
        f"· **Router** {_ms(_finite_number(result.get('router_ms')))}\n\n"
        f"**Token** vào {_display(_token_count(usage.get('prompt_tokens')))} "
        f"· ra {_display(_token_count(usage.get('completion_tokens')))} "
        f"· tổng {_display(_token_count(usage.get('total_tokens')))}\n\n"
        f"**Chế độ** {_display(result.get('mode'))} · **Lý do chọn tầng** {_display(result.get('route_reason'))}"
    )


def format_trace_markdown(trace: list[Mapping[str, Any]] | None) -> str:
    """Show execution metadata without exposing the worked solution in hint mode."""
    # Defend direct formatter callers too, without changing full-mode raw traces.
    trace = [step for step in trace if isinstance(step, Mapping)] if isinstance(trace, list) else []
    if not trace:
        return "Chưa có dữ liệu về các bước xử lý."
    lines = []
    for index, raw_step in enumerate(trace, start=1):
        step = _public_trace_metadata([raw_step])[0]
        name = step.get("step", "unknown")
        if name == "cache_hit":
            detail = (f"{_display(step.get('match_type'))} · độ tương đồng "
                      f"{_display(step.get('similarity'), '{:.3f}')}")
        else:
            latency = step.get("latency_ms")
            if latency is None and step.get("latency_s") is not None:
                latency = 1000 * step["latency_s"]
            detail = (f"{_display(step.get('tier'))} · lần {_display(step.get('attempt'))} "
                      f"· {_usd(step.get('cost_usd'))} · {_ms(latency)}")
        status = " · **Lỗi**" if raw_step.get("error") is not None else ""
        lines.append(f"{index}. **{name}** · {detail}{status}")
    return "\n".join(lines)


def format_stats_markdown(stats: Any) -> str:
    """Render /stats defensively without coercing or repairing backend values."""
    if not isinstance(stats, Mapping):
        return "Không thể hiển thị thống kê: payload /stats không hợp lệ (unknown)."

    def mapping(value):
        return value if isinstance(value, Mapping) else {}

    def count(value):
        # Reject bool, fractional floats and integers unsafe for numeric rendering.
        return _display(value if type(value) is int and _finite_number(value) is not None else None)

    def percentage(value, *, maximum=100, fraction=False):
        number = _finite_number(value)
        if number is None or number > maximum:
            return "unknown"
        return _display(number, "{:.2%}" if fraction else "{:.2f}%")

    counts = mapping(stats.get("tier_counts"))
    percentages = mapping(stats.get("tier_percentages"))
    rows = ["| Chỉ số | Giá trị |", "|---|---:|", f"| Tổng yêu cầu | {count(stats.get('total_requests'))} |"]
    for tier, label in TIER_BADGES.items():
        pct = percentage(percentages.get(tier))
        rows.append(f"| {label} | {count(counts.get(tier))} ({pct}) |")

    # RequestStore reports the hit rate as a fraction and all other percentages in [0, 100].
    hit_rate = percentage(stats.get("cache_hit_rate"), maximum=1, fraction=True)
    saved = _usd(stats.get("estimated_savings_vs_always_pro_usd"))
    saved_pct = _display(_finite_number(stats.get("estimated_savings_pct"), signed=True), "{:.2f}%")
    rows.extend([
        f"| Tổng chi phí | {_usd(_finite_number(stats.get('total_cost_usd')))} |",
        f"| Chi phí đã biết | {_usd(_finite_number(stats.get('known_cost_usd')))} |",
        f"| Yêu cầu chưa rõ chi phí | {count(stats.get('unknown_cost_requests'))} |",
        f"| Độ trễ p50 | {_ms(_finite_number(stats.get('latency_ms_p50')))} |",
        f"| Độ trễ p95 | {_ms(_finite_number(stats.get('latency_ms_p95')))} |",
        f"| Cache hit | {count(stats.get('cache_hits'))} ({hit_rate}) |",
        f"| Ước tính tiết kiệm so với luôn dùng Pro | {saved} ({saved_pct}) |",
    ])
    return "\n".join(rows)


def build_demo(client: ProxyDemoClient | None = None, *, base_url: str = _BASE_URL):
    """Construct the three tabs without launching a server or querying the proxy."""
    try:
        import gradio as gr
    except ImportError as exc:
        raise ImportError("Cần cài Gradio để mở giao diện. Chạy pip install gradio") from exc

    if client is None:
        # Chain tier Pro trên quota có giới hạn rpm có thể lâu hơn 120 s mặc định.
        client = ProxyDemoClient(base_url, timeout_s=_timeout_from_environment())
    levels = {"easy": "Dễ", "medium": "Vừa", "hard": "Khó"}
    samples = {item["id"]: item["question"] for item in DEMO_QUESTIONS}
    choices = [
        (f"{item['id']} · {levels[item['difficulty']]} · {item['note']}", item["id"])
        for item in DEMO_QUESTIONS
    ]

    def question_inputs():
        example = gr.Dropdown(choices=choices, label="Câu hỏi mẫu", value=None)
        question = gr.Textbox(label="Câu hỏi", lines=3, placeholder="Nhập đề toán hoặc chọn một câu mẫu…")
        example.change(lambda key: samples.get(key, ""), inputs=example, outputs=question)
        mode = gr.Radio(choices=list(_MODES), value="full", label="Chế độ (full = lời giải, hint = gợi ý)")
        return question, mode

    def ask(question, mode, model):
        try:
            result = client.ask(question, mode=mode, model=model)
            return (
                format_tier_badge(result["tier"], cached=result["cached"]), result["answer"],
                format_metrics_markdown(result), format_trace_markdown(result["trace"]), "",
            )
        except Exception as exc:
            return "", "", "", "", _request_error_message(exc)

    def compare(question, mode):
        try:
            result = client.compare_auto_vs_pro(question, mode=mode)
            panels = []
            for key in ("auto", "pro"):
                side = result[key]
                badge = format_tier_badge(side["tier"], cached=side["cached"])
                panels.append(f"{badge}\n\n{side['answer']}\n\n{format_metrics_markdown(side)}")
            pct = _display(result["cost_saved_pct"], "{:.2f}%")
            summary = (
                f"**Chênh lệch (Pro − Auto)** · Chi phí {_usd(result['cost_saved_usd'])} ({pct}) "
                f"· Độ trễ {_ms(result['latency_diff_ms'])}"
            )
            if result["auto"]["cached"]:
                summary += (
                    "\n\n**Auto: cache hit** — dùng lại câu trả lời đã lưu. "
                    "Chênh lệch gồm lợi ích cache, không phải mức tiết kiệm inference thuần "
                    "và không phải so sánh hai lượt inference tương đương."
                )
            else:
                summary += (
                    "\n\n**Auto: cache miss · chạy inference** — chênh lệch quan sát của lượt này, "
                    "không phải benchmark chính thức."
                )
            return *panels, summary, ""
        except Exception as exc:
            message = _request_error_message(exc)
            return "", "", "", message

    with gr.Blocks(title="Gia sư Toán", analytics_enabled=False) as app:
        with gr.Tab("Gia sư Toán"):
            question, mode = question_inputs()
            model = gr.Radio(choices=list(_MODELS), value="auto", label="Chọn tầng")
            submit = gr.Button("Hỏi gia sư", variant="primary")
            badge = gr.Markdown()
            answer = gr.Markdown()
            metrics = gr.Markdown()
            with gr.Accordion("Các bước xử lý", open=False):
                trace = gr.Markdown()
            error = gr.Markdown()
            submit.click(ask, inputs=[question, mode, model], outputs=[badge, answer, metrics, trace, error])

        with gr.Tab("So sánh (Auto vs Pro)"):
            compare_question, compare_mode = question_inputs()
            run = gr.Button("So sánh song song", variant="primary")
            summary = gr.Markdown()
            with gr.Row():
                with gr.Column():
                    gr.Markdown("### Auto")
                    auto = gr.Markdown()
                with gr.Column():
                    gr.Markdown("### Pro")
                    pro = gr.Markdown()
            compare_error = gr.Markdown()
            run.click(compare, inputs=[compare_question, compare_mode], outputs=[auto, pro, summary, compare_error])

        with gr.Tab("Thống kê"):
            refresh = gr.Button("Làm mới thống kê")
            stats = gr.Markdown()
            stats_error = gr.Markdown()
            def refresh_stats():
                try:
                    return format_stats_markdown(client.get_stats()), ""
                except Exception as exc:
                    return "", _request_error_message(exc)
            refresh.click(refresh_stats, outputs=[stats, stats_error])
    return app


if __name__ == "__main__":
    build_demo().launch()
