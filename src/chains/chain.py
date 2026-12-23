"""Prompt chaining engine for Vietnamese math tutoring (C0, C1, C2, C2-mix, C3).

Configurations:
- C0: Zero-shot direct answer ("Đáp án: ..."), 1 call on solve_tier.
- C1: Single-prompt CoT (standard step-by-step + "Đáp án: ..."), 1 call on solve_tier.
- C2: Analyze -> Solve -> Verify (retry Solve up to max_verify_retries times), all on solve_tier.
- C2-mix: Analyze & Verify on aux_tier (default 'flash'), Solve on solve_tier (default 'pro').
- C3: C2 (or C2-mix) + Tutor rewrite only after Verify passes.

All calls go through an injectable client_factory(tier) so offline unit tests never touch network.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
import json
import math
from numbers import Integral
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
    final_text: str | None
    solved_text: str | None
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


def _render_prompt(template: str, **values: str) -> str:
    """Substitute supplied slots in the original template, never inserted data.

    Match only named slots, leaving other JSON/LaTeX braces untouched. A
    callable replacement also keeps backslashes in values literal.
    """
    if not values:
        return template
    slots = "|".join(re.escape("{" + name + "}") for name in values)
    return re.sub(slots, lambda match: values[match.group()[1:-1]], template)


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Read one unambiguous, strict JSON object, allowing prose/code fences.

    Decode the complete object (including nested values and escaped strings),
    then inspect *both* surrounding spans. Never prefer a fenced verdict over
    another object or salvage a nested object from a malformed envelope.
    """
    if not text:
        return None
    stripped = text.strip()

    def unique_object(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("Duplicate JSON key")
            obj[key] = value
        return obj

    def reject_constant(value):
        raise ValueError("Non-standard JSON constant")

    decoder = json.JSONDecoder(
        object_pairs_hook=unique_object, parse_constant=reject_constant,
    )
    obj = None
    position = 0
    while position < len(stripped):
        char = stripped[position]
        if char == "[":
            # Balanced prose labels/citations are not JSON envelopes. An
            # object inside brackets, however, must not be extracted from an
            # array (including an array embedded in surrounding prose).
            end = stripped.find("]", position + 1)
            if end == -1 or any(ch in stripped[position + 1:end] for ch in "{}[]"):
                return None
            position = end + 1
        elif char == "{":
            # Numeric set notation in mathematical prose is not an object.
            # Keep this exception narrow: malformed JSON such as {broken}
            # or {hop_le: true} must still invalidate the entire response.
            math_set = re.match(
                r"\{\s*[+-]?\d+(?:\.\d+)?(?:\s*,\s*[+-]?\d+(?:\.\d+)?)*\s*\}",
                stripped[position:],
            )
            if math_set:
                position += math_set.end()
                continue
            if obj is not None:
                return None
            try:
                obj, position = decoder.raw_decode(stripped, position)
            except (ValueError, RecursionError):
                return None
            if not isinstance(obj, dict):
                return None
        elif char in "}]":
            return None
        else:
            position += 1
    return obj


def _valid_analysis(value: dict[str, Any]) -> bool:
    """Structural usefulness only; this does not certify a mathematical plan."""
    if set(value) != {"dang_bai", "kien_thuc", "ke_hoach"}:
        return False
    if not isinstance(value["dang_bai"], str) or not value["dang_bai"].strip():
        return False
    return all(
        isinstance(value[key], list) and bool(value[key])
        and all(isinstance(item, str) and bool(item.strip()) for item in value[key])
        for key in ("kien_thuc", "ke_hoach")
    )


def _read_attr(resp: Any, key: str) -> Any:
    if isinstance(resp, Mapping):
        return resp.get(key)
    return getattr(resp, key, None)


def _response_error(value: Any, step: str) -> str | None:
    """Only absent/None/empty string mean no error; never coerce payloads.

    Preserve bounded identifier-style adapter codes for compatibility. Free-form
    messages may contain credentials: replace them, not stringify or log them.
    All non-string values (including false/empty containers) fail closed.
    """
    if value is None:
        return None
    if type(value) is str:
        if value == "":
            return None
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]{0,127}", value):
            return value
        return f"{step}_response_error"
    return f"{step}_invalid_error"


def _token_count(value: Any) -> int | None:
    """Accept counts, not coercible strings, booleans or fractional tokens."""
    return value if type(value) is int and value >= 0 else None


def _measurement(value: Any) -> float | None:
    """Normalize spend/duration to a finite non-negative JSON number."""
    if type(value) not in (int, float) or value < 0:
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _sum_optional(values: list[int | float | None]) -> int | float | None:
    """Unknown propagates; invalid observations or overflowing sums are unknown.

    Shared with proxy accounting, so preserve integer sums without rounding.
    Field-specific token validation happens at the response boundary.
    """
    if not values or any(
        type(v) not in (int, float) or v < 0
        or (type(v) is float and not math.isfinite(v))
        for v in values
    ):
        return None
    try:
        total = sum(values)
    except OverflowError:
        return None
    return None if type(total) is float and not math.isfinite(total) else total


def _invoke_step(
    client_factory: Callable[[str], Any],
    tier: str,
    step: str,
    prompt: str,
    attempt: int = 1,
    parse_json: bool = False,
) -> StepTrace:
    try:
        client = client_factory(tier)
        resp = client.generate(prompt)
    except Exception as exc:
        if step not in ("analyze", "solve", "verify", "tutor"):
            # Direct-answer configurations retain their runner error contract.
            raise
        # Exception bodies may contain credentials. No response means usage
        # and spend are unknown, not zero; retain the attempted call in trace.
        return StepTrace(
            step=step, tier=tier, attempt=attempt, text="",
            error=f"{step}_transport_{type(exc).__name__}",
        )
    raw_text = _read_attr(resp, "text")
    # Response validation also applies to direct answers; this is separate
    # from the transport-exception policy above (C0/C1 still raise).
    text = raw_text if isinstance(raw_text, str) else ""
    error = _response_error(_read_attr(resp, "error"), step)
    extra = _read_attr(resp, "extra")
    # Nested adapter metadata has its own explicit-marker contract; do not
    # weaken the stricter top-level error boundary or echo untrusted payloads.
    nested_error = extra.get("error") if isinstance(extra, Mapping) else None
    if not error and (
        nested_error is True
        or (isinstance(nested_error, str) and len(nested_error) > 0)
        or (isinstance(nested_error, Mapping) and len(nested_error) > 0)
    ):
        error = f"{step}_extra_error"
    if step in ("solve", "verify", "tutor", "solve_zero_shot", "solve_cot") and not error and not text.strip():
        error = f"{step}_invalid_text"
    parsed = _extract_json_object(text) if parse_json and not error else None
    usage_missing = isinstance(extra, Mapping) and extra.get("usage_missing") is True
    # Current-attempt usage cannot establish the full spend of unknown retries.
    cost_unknown = usage_missing or (
        isinstance(extra, Mapping) and extra.get("prior_attempt_usage_unknown") is True
    )
    return StepTrace(
        step=step,
        tier=tier,
        attempt=attempt,
        text=text,
        input_tokens=None if usage_missing else _token_count(_read_attr(resp, "input_tokens")),
        output_tokens=None if usage_missing else _token_count(_read_attr(resp, "output_tokens")),
        thinking_tokens=None if usage_missing else _token_count(_read_attr(resp, "thinking_tokens")),
        cost_usd=None if cost_unknown else _measurement(_read_attr(resp, "cost_usd")),
        latency_s=_measurement(_read_attr(resp, "latency_s")),
        parsed_json=parsed,
        error=error,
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
    """Execute one prompt chain configuration on a single math question.

    max_verify_retries accepts nonnegative numbers.Integral values, excluding
    bool. Validate even for C0/C1, before constructing any client.
    """
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string")
    if not isinstance(config, str) or config not in CHAIN_CONFIGS:
        raise ValueError(f"config must be one of {CHAIN_CONFIGS}, got {config!r}")
    # Validate both fields even when this configuration does not use aux_tier.
    # Check the type before membership so unhashable inputs fail consistently.
    valid_tiers = ("local", "flash", "pro")
    for name, tier in (("solve_tier", solve_tier), ("aux_tier", aux_tier)):
        if not isinstance(tier, str) or tier not in valid_tiers:
            raise ValueError(f"{name} must be one of {valid_tiers}, got {tier!r}")
    if not isinstance(tutor_mode, str) or tutor_mode not in TUTOR_MODES:
        raise ValueError(f"tutor_mode must be one of {TUTOR_MODES}, got {tutor_mode!r}")
    if isinstance(max_verify_retries, bool) or not isinstance(max_verify_retries, Integral):
        raise ValueError("max_verify_retries must be a nonnegative integer (not bool)")
    # Normalize Integral implementations before arithmetic (e.g. fixed-width
    # numpy integers), retaining Python's unbounded integer retry budget.
    max_verify_retries = int(max_verify_retries)
    if max_verify_retries < 0:
        raise ValueError("max_verify_retries must be a nonnegative integer (not bool)")

    if client_factory is not None and not callable(client_factory):
        raise ValueError("client_factory must be callable or None")
    factory = _default_client_factory if client_factory is None else client_factory
    traces: list[StepTrace] = []

    if config == "C0":
        t = _invoke_step(factory, solve_tier, "solve_zero_shot", _render_prompt(_ZERO_SHOT_PROMPT, question=question))
        traces.append(t)
        answer = None if t.error else t.text
        return _finalize_result(config, question, answer, answer, None, None, 0, traces)

    if config == "C1":
        t = _invoke_step(factory, solve_tier, "solve_cot", _render_prompt(_COT_PROMPT, question=question))
        traces.append(t)
        answer = None if t.error else t.text
        return _finalize_result(config, question, answer, answer, None, None, 0, traces)

    # C2 / C2-mix / C3 / C3-mix. Preflight every required local file
    # before constructing any client. Keep these strings invocation-local:
    # retries and Tutor must not reload files changed during generation.
    prompt_names = ["analyze.txt", "solve.txt", "verify.txt"]
    if config in ("C3", "C3-mix"):
        prompt_names.append("tutor.txt")
    prompts = {name: _load_prompt(name) for name in prompt_names}

    is_mix = config.endswith("-mix")
    analyze_tier = aux_tier if is_mix else solve_tier
    verify_tier = aux_tier if is_mix else solve_tier

    analyze_prompt = _render_prompt(prompts["analyze.txt"], question=question)
    try:
        t_analyze = _invoke_step(factory, analyze_tier, "analyze", analyze_prompt, attempt=1, parse_json=True)
    except Exception as exc:
        # No response telemetry exists on this path. Never expose exception
        # bodies (which can contain credentials) or fabricate zero spend.
        t_analyze = StepTrace(
            step="analyze", tier=analyze_tier, attempt=1, text="",
            error=f"analyze_transport_{type(exc).__name__}",
        )
    traces.append(t_analyze)
    if not t_analyze.error:
        if t_analyze.parsed_json is None:
            t_analyze.error = "analyze_invalid_json"
        elif not _valid_analysis(t_analyze.parsed_json):
            t_analyze.error = "analyze_invalid_schema"
    if t_analyze.error:
        t_analyze.parsed_json = None
        return _finalize_result(config, question, None, None, None, None, 0, traces)
    analysis_str = json.dumps(t_analyze.parsed_json, ensure_ascii=False)

    solve_tpl = prompts["solve.txt"]
    verify_tpl = prompts["verify.txt"]

    feedback = ""
    solved_text = ""
    verify_passed: bool | None = None
    verify_loops = 0

    for attempt in range(1, max_verify_retries + 2):
        feedback_block = (
            f"\nLưu ý sửa lỗi từ lần kiểm tra trước:\n{feedback}\n" if feedback else ""
        )
        solve_prompt = _render_prompt(
            solve_tpl, question=question, analysis=analysis_str,
            feedback_block=feedback_block,
        )
        t_solve = _invoke_step(factory, solve_tier, "solve", solve_prompt, attempt=attempt)
        traces.append(t_solve)
        if t_solve.error:
            # Never verify failed/empty content (or reuse a previous attempt).
            return _finalize_result(config, question, None, None, None, None, verify_loops, traces)
        solved_text = t_solve.text

        verify_prompt = _render_prompt(verify_tpl, question=question, solution=solved_text)
        t_verify = _invoke_step(factory, verify_tier, "verify", verify_prompt, attempt=attempt, parse_json=True)
        traces.append(t_verify)
        verify_loops += 1

        if t_verify.error:
            # A syntactically valid verdict cannot override transport failure.
            verify_passed = None
            break
        verdict = t_verify.parsed_json or {}
        if "loi" in verdict and not isinstance(verdict["loi"], str):
            # A present feedback field must be text, even for acceptance.
            # Keep the actual Verify trace/telemetry, but never stringify an
            # invalid payload into a retry instruction or authorize Tutor.
            t_verify.error = "verify_unknown"
            verify_passed = None
            break
        hop_le = verdict.get("hop_le")
        if hop_le is True:
            verify_passed = True
            break
        elif hop_le is False:
            verify_passed = False
            feedback = verdict.get("loi") or "Lời giải có lỗi tính toán hoặc lập luận, hãy kiểm tra lại."
        else:
            # Malformed verify JSON: stop retrying blindly and record unknown verdict
            verify_passed = None
            break

    final_text = solved_text
    applied_tutor_mode: str | None = None
    if config in ("C3", "C3-mix") and verify_passed is not True:
        # Keep the attempted solution for diagnostics, never as a verified
        # tutoring answer. Reuse the final Verify trace so callers can surface
        # the error without a schema change or a fictitious (billable) step.
        verify_error = "verify_failed" if verify_passed is False else "verify_unknown"
        t_verify.error = t_verify.error or verify_error
        final_text = (
            "Chưa thể tạo hướng dẫn gia sư: lời giải không vượt qua kiểm tra."
            if verify_passed is False
            else "Chưa thể tạo hướng dẫn gia sư: chưa xác định được tính hợp lệ của lời giải."
        )
    elif config in ("C3", "C3-mix"):
        applied_tutor_mode = tutor_mode
        tutor_prompt = _render_prompt(
            prompts["tutor.txt"], mode=tutor_mode,
            question=question, solution=solved_text,
        )
        t_tutor = _invoke_step(factory, solve_tier, "tutor", tutor_prompt, attempt=1)
        traces.append(t_tutor)
        final_text = None if t_tutor.error else t_tutor.text
        if t_tutor.error:
            applied_tutor_mode = None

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
    final_text: str | None,
    solved_text: str | None,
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
        input_tokens=in_tok,
        output_tokens=out_tok,
        thinking_tokens=thk_tok,
        cost_usd=cost,
        latency_s=lat,
        traces=traces,
    )
