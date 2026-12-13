"""Prompt chaining engine for Vietnamese math tutoring (C0, C1, C2, C2-mix, C3).

Configurations:
- C0: Zero-shot direct answer ("Đáp án: ..."), 1 call on solve_tier.
- C1: Single-prompt CoT (standard step-by-step + "Đáp án: ..."), 1 call on solve_tier.
- C2: Analyze -> Solve -> Verify (retry Solve up to max_verify_retries times), all on solve_tier.
- C2-mix: Analyze & Verify on aux_tier (default 'flash'), Solve on solve_tier (default 'pro').
- C3: C2 (or C2-mix) + Tutor rewrite in 'full' or 'hint' pedagogical mode.

All calls go through an injectable client_factory(tier) so offline unit tests never touch network.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import re
from typing import Any, Callable

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
CHAIN_CONFIGS = ("C0", "C1", "C2", "C2-mix", "C3", "C3-mix")
TUTOR_MODES = ("full", "hint")

_ZERO_SHOT_PROMPT = (
    "Giải ngắn gọn bài toán sau và chỉ ghi dòng cuối cùng theo định dạng: "
    "Đáp án: <kết quả cuối cùng>\n\nĐề bài:\n{question}"
)
_COT_PROMPT = (
    "Hãy giải chi tiết từng bước bài toán tiếng Việt sau (giữ nguyên ký hiệu LaTeX). "
    "Ở dòng cuối cùng, bắt buộc ghi rõ: Đáp án: <kết quả cuối cùng>\n\nĐề bài:\n{question}"
)


@dataclass
class StepTrace:
    step: str
    tier: str
    attempt: int
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None
    cost_usd: float | None = None
    latency_s: float | None = None
    parsed_json: dict[str, Any] | None = None
    error: str | None = None


@dataclass
class ChainResult:
    config: str
    question: str
    final_text: str
    solved_text: str
    tutor_mode: str | None = None
    verify_passed: bool | None = None
    verify_loops: int = 0
    total_calls: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None
    cost_usd: float | None = None
    latency_s: float | None = None
    traces: list[StepTrace] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Extract the first valid JSON object from model text (handles markdown code fences)."""
    if not text:
        return None
    stripped = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, flags=re.DOTALL | re.IGNORECASE)
    candidates = [fence.group(1)] if fence else []
    candidates.append(stripped)
    brace_start = stripped.find("{")
    brace_end = stripped.rfind("}")
    if brace_start != -1 and brace_end > brace_start:
        candidates.append(stripped[brace_start : brace_end + 1])
    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    return None


def _read_attr(resp: Any, key: str) -> Any:
    if isinstance(resp, dict):
        return resp.get(key)
    return getattr(resp, key, None)


def _sum_optional(values: list[int | float | None]) -> int | float | None:
    """Sum numeric values; return None if any observation is missing/unknown (never coerce None -> 0)."""
    if not values or any(v is None for v in values):
        return None
    return sum(values)


def _invoke_step(
    client_factory: Callable[[str], Any],
    tier: str,
    step: str,
    prompt: str,
    attempt: int = 1,
    parse_json: bool = False,
) -> StepTrace:
    client = client_factory(tier)
    resp = client.generate(prompt)
    text = str(_read_attr(resp, "text") or "")
    parsed = _extract_json_object(text) if parse_json else None
    return StepTrace(
        step=step,
        tier=tier,
        attempt=attempt,
        text=text,
        input_tokens=_read_attr(resp, "input_tokens"),
        output_tokens=_read_attr(resp, "output_tokens"),
        thinking_tokens=_read_attr(resp, "thinking_tokens"),
        cost_usd=_read_attr(resp, "cost_usd"),
        latency_s=_read_attr(resp, "latency_s"),
        parsed_json=parsed,
        error=_read_attr(resp, "error"),
    )


def _default_client_factory(tier: str) -> Any:
    from src.llm_client import get_client

    return get_client(tier)


def run_chain(
    question: str,
    *,
    config: str = "C2",
    solve_tier: str = "pro",
    aux_tier: str = "flash",
    tutor_mode: str = "full",
    max_verify_retries: int = 2,
    client_factory: Callable[[str], Any] | None = None,
) -> ChainResult:
    """Execute one prompt chain configuration on a single math question."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string")
    if config not in CHAIN_CONFIGS:
        raise ValueError(f"config must be one of {CHAIN_CONFIGS}, got {config!r}")
    if tutor_mode not in TUTOR_MODES:
        raise ValueError(f"tutor_mode must be one of {TUTOR_MODES}, got {tutor_mode!r}")
    if max_verify_retries < 0:
        raise ValueError("max_verify_retries must be >= 0")

    factory = client_factory or _default_client_factory
    traces: list[StepTrace] = []

    if config == "C0":
        t = _invoke_step(factory, solve_tier, "solve_zero_shot", _ZERO_SHOT_PROMPT.replace("{question}", question))
        traces.append(t)
        return _finalize_result(config, question, t.text, t.text, None, None, 0, traces)

    if config == "C1":
        t = _invoke_step(factory, solve_tier, "solve_cot", _COT_PROMPT.replace("{question}", question))
        traces.append(t)
        return _finalize_result(config, question, t.text, t.text, None, None, 0, traces)

    # C2 / C2-mix / C3 / C3-mix
    is_mix = config.endswith("-mix")
    analyze_tier = aux_tier if is_mix else solve_tier
    verify_tier = aux_tier if is_mix else solve_tier

    analyze_prompt = _load_prompt("analyze.txt").replace("{question}", question)
    t_analyze = _invoke_step(factory, analyze_tier, "analyze", analyze_prompt, attempt=1, parse_json=True)
    traces.append(t_analyze)
    analysis_str = (
        json.dumps(t_analyze.parsed_json, ensure_ascii=False)
        if t_analyze.parsed_json is not None
        else t_analyze.text
    )

    solve_tpl = _load_prompt("solve.txt")
    verify_tpl = _load_prompt("verify.txt")

    feedback = ""
    solved_text = ""
    verify_passed: bool | None = None
    verify_loops = 0

    for attempt in range(1, max_verify_retries + 2):
        feedback_block = (
            f"\nLưu ý sửa lỗi từ lần kiểm tra trước:\n{feedback}\n" if feedback else ""
        )
        solve_prompt = (
            solve_tpl.replace("{question}", question)
            .replace("{analysis}", analysis_str)
            .replace("{feedback_block}", feedback_block)
        )
        t_solve = _invoke_step(factory, solve_tier, "solve", solve_prompt, attempt=attempt)
        traces.append(t_solve)
        solved_text = t_solve.text

        verify_prompt = verify_tpl.replace("{question}", question).replace("{solution}", solved_text)
        t_verify = _invoke_step(factory, verify_tier, "verify", verify_prompt, attempt=attempt, parse_json=True)
        traces.append(t_verify)
        verify_loops += 1

        verdict = t_verify.parsed_json or {}
        hop_le = verdict.get("hop_le")
        if hop_le is True:
            verify_passed = True
            break
        elif hop_le is False:
            verify_passed = False
            feedback = str(verdict.get("loi") or "Lời giải có lỗi tính toán hoặc lập luận, hãy kiểm tra lại.")
        else:
            # Malformed verify JSON: stop retrying blindly and record unknown verdict
            verify_passed = None
            break

    final_text = solved_text
    applied_tutor_mode: str | None = None
    if config in ("C3", "C3-mix"):
        applied_tutor_mode = tutor_mode
        tutor_prompt = (
            _load_prompt("tutor.txt")
            .replace("{mode}", tutor_mode)
            .replace("{question}", question)
            .replace("{solution}", solved_text)
        )
        t_tutor = _invoke_step(factory, solve_tier, "tutor", tutor_prompt, attempt=1)
        traces.append(t_tutor)
        final_text = t_tutor.text

    return _finalize_result(
        config,
        question,
        final_text,
        solved_text,
        applied_tutor_mode,
        verify_passed,
        verify_loops,
        traces,
    )


def _finalize_result(
    config: str,
    question: str,
    final_text: str,
    solved_text: str,
    tutor_mode: str | None,
    verify_passed: bool | None,
    verify_loops: int,
    traces: list[StepTrace],
) -> ChainResult:
    in_tok = _sum_optional([t.input_tokens for t in traces])
    out_tok = _sum_optional([t.output_tokens for t in traces])
    thk_tok = _sum_optional([t.thinking_tokens for t in traces])
    cost = _sum_optional([t.cost_usd for t in traces])
    lat = _sum_optional([t.latency_s for t in traces])
    return ChainResult(
        config=config,
        question=question,
        final_text=final_text,
        solved_text=solved_text,
        tutor_mode=tutor_mode,
        verify_passed=verify_passed,
        verify_loops=verify_loops,
        total_calls=len(traces),
        input_tokens=int(in_tok) if in_tok is not None else None,
        output_tokens=int(out_tok) if out_tok is not None else None,
        thinking_tokens=int(thk_tok) if thk_tok is not None else None,
        cost_usd=float(cost) if cost is not None else None,
        latency_s=float(lat) if lat is not None else None,
        traces=traces,
    )
