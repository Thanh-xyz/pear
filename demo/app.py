"""Vietnamese math tutor demo. Run with python demo/app.py against a local proxy."""
from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any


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


class ProxyDemoClient:
    """Transport receives (method, path, payload) and may be called concurrently."""

    def __init__(
        self,
        base_url: str = _BASE_URL,
        *,
        transport: Callable[[str, str, dict | None], dict] | None = None,
        timeout_s: float = 120.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self._transport = transport if transport is not None else self._http

    def _http(self, method: str, path: str, payload: dict | None) -> dict[str, Any]:
        import httpx

        try:
            response = httpx.request(method, self.base_url + path, json=payload, timeout=self.timeout_s)
            response.raise_for_status()
        except httpx.HTTPError:
            raise RuntimeError("Không thể hoàn tất yêu cầu tới proxy.") from None
        return response.json()

    def ask(self, question: str, *, mode: str = "full", model: str = "auto") -> dict[str, Any]:
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        if mode not in _MODES:
            raise ValueError(f"mode must be one of {_MODES}")
        if model not in _MODELS:
            raise ValueError(f"model must be one of {_MODELS}")

        payload = {"model": model, "mode": mode, "messages": [{"role": "user", "content": question}]}
        response = self._transport("POST", "/v1/chat/completions", payload)
        try:
            answer = response["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ValueError("Missing answer in proxy response") from None
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Empty answer in proxy response")

        router = response.get("x_router") or {}
        usage = response.get("usage") or {}
        resolved_mode = router.get("mode", mode)
        raw_trace = router.get("trace") or []
        if resolved_mode == "hint":
            trace = [
                {k: v for k, v in step.items() if k not in ("text", "solution")}
                if isinstance(step, dict)
                else step
                for step in raw_trace
            ]
        else:
            trace = raw_trace
        return {
            "answer": answer,
            "usage": {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None, **usage},
            "tier": router.get("tier", response.get("model")),
            "route_reason": router.get("route_reason"),
            "cached": router.get("cached", False),
            "cost_usd": router.get("cost_usd"),
            "latency_ms": router.get("latency_ms"),
            "router_ms": router.get("router_ms"),
            "mode": resolved_mode,
            "trace": trace,
        }

    def compare_auto_vs_pro(self, question: str, *, mode: str = "full") -> dict[str, Any]:
        """Run both requests in parallel. Each difference is Pro minus Auto."""
        with ThreadPoolExecutor(max_workers=2) as pool:
            auto_job = pool.submit(self.ask, question, mode=mode, model="auto")
            pro_job = pool.submit(self.ask, question, mode=mode, model="pro")
            auto, pro = auto_job.result(), pro_job.result()

        saved = pct = latency_diff = None
        if auto["cost_usd"] is not None and pro["cost_usd"] is not None:
            saved = pro["cost_usd"] - auto["cost_usd"]
            if pro["cost_usd"] > 0:
                pct = 100 * saved / pro["cost_usd"]
        if auto["latency_ms"] is not None and pro["latency_ms"] is not None:
            latency_diff = pro["latency_ms"] - auto["latency_ms"]
        return {
            "auto": auto, "pro": pro, "cost_saved_usd": saved,
            "cost_saved_pct": pct, "latency_diff_ms": latency_diff,
        }

    def get_stats(self) -> dict[str, Any]:
        return self._transport("GET", "/stats", None)

    def get_health(self) -> dict[str, Any]:
        return self._transport("GET", "/health", None)


def _display(value: Any, template: str = "{}") -> str:
    return "unknown" if value is None else template.format(value)


def _usd(value: float | None) -> str:
    return _display(value, "${:.8f}")


def _ms(value: float | None) -> str:
    return _display(value, "{:.2f} ms")


def format_tier_badge(tier: str | None, *, cached: bool = False) -> str:
    label = TIER_BADGES.get(tier, "Tầng chưa rõ (unknown)")
    return f"**{label}**" + (" · **Cache hit**" if cached else "")


def format_metrics_markdown(result: dict[str, Any]) -> str:
    usage = result.get("usage") or {}
    return (
        f"**Chi phí** {_usd(result.get('cost_usd'))} · **Độ trễ** {_ms(result.get('latency_ms'))} "
        f"· **Router** {_ms(result.get('router_ms'))}\n\n"
        f"**Token** vào {_display(usage.get('prompt_tokens'))} · ra {_display(usage.get('completion_tokens'))} "
        f"· tổng {_display(usage.get('total_tokens'))}\n\n"
        f"**Chế độ** {_display(result.get('mode'))} · **Lý do chọn tầng** {_display(result.get('route_reason'))}"
    )


def format_trace_markdown(trace: list[dict[str, Any]] | None) -> str:
    """Show execution metadata without exposing the worked solution in hint mode."""
    if not trace:
        return "Chưa có dữ liệu về các bước xử lý."
    lines = []
    for index, step in enumerate(trace, start=1):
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
        status = " · **Lỗi**" if step.get("error") is not None else ""
        lines.append(f"{index}. **{name}** · {detail}{status}")
    return "\n".join(lines)


def format_stats_markdown(stats: dict[str, Any]) -> str:
    counts = stats.get("tier_counts") or {}
    percentages = stats.get("tier_percentages") or {}
    rows = ["| Chỉ số | Giá trị |", "|---|---:|", f"| Tổng yêu cầu | {_display(stats.get('total_requests'))} |"]
    for tier, label in TIER_BADGES.items():
        pct = _display(percentages.get(tier), "{:.2f}%")
        rows.append(f"| {label} | {_display(counts.get(tier))} ({pct}) |")

    # RequestStore reports the hit rate as a fraction and all other percentages in [0, 100].
    hit_rate = _display(stats.get("cache_hit_rate"), "{:.2%}")
    saved = _usd(stats.get("estimated_savings_vs_always_pro_usd"))
    saved_pct = _display(stats.get("estimated_savings_pct"), "{:.2f}%")
    rows.extend([
        f"| Tổng chi phí | {_usd(stats.get('total_cost_usd'))} |",
        f"| Chi phí đã biết | {_usd(stats.get('known_cost_usd'))} |",
        f"| Yêu cầu chưa rõ chi phí | {_display(stats.get('unknown_cost_requests'))} |",
        f"| Độ trễ p50 | {_ms(stats.get('latency_ms_p50'))} |",
        f"| Độ trễ p95 | {_ms(stats.get('latency_ms_p95'))} |",
        f"| Cache hit | {_display(stats.get('cache_hits'))} ({hit_rate}) |",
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
        client = ProxyDemoClient(base_url)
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
        result = client.ask(question, mode=mode, model=model)
        return (
            format_tier_badge(result["tier"], cached=result["cached"]), result["answer"],
            format_metrics_markdown(result), format_trace_markdown(result["trace"]),
        )

    def compare(question, mode):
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
        return *panels, summary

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
            submit.click(ask, inputs=[question, mode, model], outputs=[badge, answer, metrics, trace])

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
            run.click(compare, inputs=[compare_question, compare_mode], outputs=[auto, pro, summary])

        with gr.Tab("Thống kê"):
            refresh = gr.Button("Làm mới thống kê")
            stats = gr.Markdown()
            refresh.click(lambda: format_stats_markdown(client.get_stats()), outputs=stats)
    return app


if __name__ == "__main__":
    build_demo().launch()
