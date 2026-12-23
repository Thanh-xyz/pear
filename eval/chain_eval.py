"""Offline Week 5 chain log evaluation, Agg plots, and Tutor qualitative rubric/agreement tools."""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import fmean
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from src import metrics
from src.chains.chain import CHAIN_CONFIGS, TUTOR_MODES

RUBRIC_CRITERIA: tuple[str, ...] = ("correctness", "clarity", "pedagogy", "natural_vi")
RUBRIC_MIN_SCORE = 1
RUBRIC_MAX_SCORE = 5

TUTOR_RUBRIC: dict[str, dict[str, Any]] = {
    "correctness": {
        "label_vi": "Đúng (toán học)",
        "description": "Tính chính xác về mặt toán học của lập luận, phép biến đổi và đáp số.",
        "scale": (1, 2, 3, 4, 5),
    },
    "clarity": {
        "label_vi": "Rõ ràng",
        "description": "Cấu trúc trình bày mạch lạc, từng bước dễ hiểu, ký hiệu nhất quán.",
        "scale": (1, 2, 3, 4, 5),
    },
    "pedagogy": {
        "label_vi": "Sư phạm",
        "description": "Gợi mở tư duy cho học sinh; ở chế độ hint không được làm lộ đáp án cuối cùng.",
        "scale": (1, 2, 3, 4, 5),
    },
    "natural_vi": {
        "label_vi": "Tiếng Việt tự nhiên",
        "description": "Ngôn ngữ tiếng Việt tự nhiên, chuẩn mực sư phạm, không dịch máy gượng ép.",
        "scale": (1, 2, 3, 4, 5),
    },
}

SAME_FAMILY_BIAS_NOTE = (
    "Hạn chế: LLM-judge cùng họ model (ví dụ Gemini chấm lời giải do Gemini sinh ra) "
    "có thể thiên vị văn phong và cách lập luận quen thuộc của chính nó; cần đối chiếu "
    "với điểm chấm tay độc lập của con người."
)

_CONFIG_ORDER = {name: idx for idx, name in enumerate(CHAIN_CONFIGS)}


def _invalid_json_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant: {value}")


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field {key!r}")
        result[key] = value
    return result


def _validate_record(row: Any, location: str) -> tuple:
    """Validate producer outcomes, without filling missing labels or telemetry."""
    def fail(message):
        raise ValueError(f"{location}: {message}")

    if not isinstance(row, Mapping):
        fail("expected record object")
    for field in ("id", "split", "config"):
        if not isinstance(row.get(field), str) or not row[field].strip():
            fail(f"{field} must be a non-empty string")
    if row["config"] not in CHAIN_CONFIGS:
        fail("unknown config")
    mode = row.get("tutor_mode", row.get("mode"))
    if mode is not None and mode not in TUTOR_MODES:
        fail("invalid tutor mode")
    if "mode" in row and "tutor_mode" in row and row["mode"] != row["tutor_mode"]:
        fail("conflicting mode/tutor_mode")
    if "label" in row and (type(row["label"]) is not int or row["label"] not in (1, 2, 3)):
        fail("label must be 1, 2 or 3 (no inferred label)")
    error = row.get("error")
    if error is not None and (not isinstance(error, str) or not error.strip()):
        fail("error must be null or non-empty string")
    for field in ("correct", "verify_passed"):
        if row.get(field) is not None and type(row[field]) is not bool:
            fail(f"{field} must be boolean or null")
    if error and row.get("correct") is not None:
        fail("error outcome cannot have a grade")
    if not error and not (isinstance(row.get("final_text"), str) and row["final_text"].strip()):
        fail("successful outcome requires non-empty final_text")
    if row.get("final_text") is not None and not isinstance(row["final_text"], str):
        fail("final_text must be string or null")
    for field in ("cost_usd", "latency_s", "known_cost_lower_bound_usd"):
        value = row.get(field)
        if value is not None and (_finite_number(value) is None or value < 0):
            fail(f"{field} must be finite nonnegative number or null")
    for field in ("verify_loops", "total_calls", "input_tokens", "output_tokens", "thinking_tokens", "reasoning_tokens"):
        value = row.get(field)
        if value is not None and (type(value) is not int or value < 0):
            fail(f"{field} must be nonnegative integer or null")
    return row["split"], row["id"], row["config"], mode


def load_chain_records(
    jsonl_path: str | Path,
    *,
    split_name: str | None = None,
    configs: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    """Load chain checkpoint records from a JSONL file without network calls."""
    path = Path(jsonl_path)
    config_filter = set(configs) if configs is not None else None
    records: list[dict[str, Any]] = []
    seen: dict[tuple, int] = {}
    with path.open(encoding="utf-8") as stream:
        for line_no, raw_line in enumerate(stream, 1):
            if not raw_line.strip():
                continue
            try:
                record = json.loads(raw_line, parse_constant=_invalid_json_constant,
                                    object_pairs_hook=_unique_json_object)
            except ValueError as exc:
                raise ValueError(f"Invalid JSON at line {line_no} in {path}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"Expected JSON object at line {line_no} in {path}")
            key = _validate_record(record, f"{path} line {line_no}")
            if key in seen:
                raise ValueError(f"{path} line {line_no}: duplicate record; first at line {seen[key]}")
            seen[key] = line_no
            if split_name is not None and record.get("split") != split_name:
                continue
            if config_filter is not None and record.get("config") not in config_filter:
                continue
            records.append(record)
    return records


def _is_valid_record(row: Mapping[str, Any]) -> bool:
    if row.get("error"):
        return False
    if not (isinstance(row.get("final_text"), str) and row["final_text"].strip()):
        return False
    return True


def _finite_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        return None
    try:
        num = float(value)
    except (OverflowError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _summarize_group(config: str, group: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    total = len(group)
    valid = [row for row in group if _is_valid_record(row)]
    graded = [row["correct"] for row in valid if isinstance(row.get("correct"), bool)]

    label3_rows = [row for row in group if type(row.get("label")) is int and row.get("label") == 3]
    label3_valid = [row for row in valid if type(row.get("label")) is int and row.get("label") == 3]
    label3_graded = sum(1 for row in label3_valid if isinstance(row.get("correct"), bool))
    label3_rescue_count = sum(1 for row in label3_valid if row.get("correct") is True)
    label3_total = len(label3_rows)

    costs = [_finite_number(row.get("cost_usd")) for row in group]
    known_costs = [c for c in costs if c is not None]
    strict_total_cost = metrics.total_cost(costs)
    known_total_cost = metrics.total_cost(known_costs) if known_costs else None
    unknown_cost_count = total - len(known_costs)

    latencies = [_finite_number(row.get("latency_s")) for row in group]
    loops = [
        int(row["verify_loops"])
        for row in group
        if type(row.get("verify_loops")) is int and row["verify_loops"] >= 0
    ]
    loops_dist = dict(sorted(Counter(loops).items()))

    verify_verdicts = [row.get("verify_passed") for row in valid if isinstance(row.get("verify_passed"), bool)]

    return {
        "config": config,
        "n_total": total,
        "n_valid": len(valid),
        "n_graded": len(graded),
        "n_error": total - len(valid),
        "accuracy": metrics.accuracy(graded),
        "label3_total": label3_total,
        "label3_graded": label3_graded,
        "label3_rescue_count": label3_rescue_count,
        "label3_rescued": label3_rescue_count,
        "label3_rescue_rate": (label3_rescue_count / label3_total) if label3_total > 0 else None,
        "label3_rescue_rate_graded": (label3_rescue_count / label3_graded) if label3_graded > 0 else None,
        "total_cost_usd": strict_total_cost,
        "known_cost_usd": known_total_cost,
        "unknown_cost_count": unknown_cost_count,
        "mean_cost_usd": (strict_total_cost / total) if (strict_total_cost is not None and total > 0) else None,
        "mean_cost_known_usd": (known_total_cost / len(known_costs)) if (known_total_cost is not None and known_costs) else None,
        "latency_s_p50": metrics.latency_p50(latencies),
        "latency_s_p95": metrics.latency_p95(latencies),
        "mean_verify_loops": fmean(loops) if loops else None,
        "verify_loops_distribution": loops_dist,
        "verify_pass_rate": metrics.accuracy(verify_verdicts),
    }


def summarize_chain_logs(
    records: Sequence[Mapping[str, Any]],
    *,
    configs: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Summarize chain execution logs per config (C0-C3) and overall, including label-3 rescue."""
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    seen: dict[tuple, int] = {}
    for index, row in enumerate(records, 1):
        key = _validate_record(row, f"record {index}")
        if key in seen:
            raise ValueError(f"record {index}: duplicate record; first at record {seen[key]}")
        seen[key] = index
        cfg = row.get("config")
        if not isinstance(cfg, str) or not cfg.strip():
            raise ValueError("Each chain record must have a non-empty string 'config'")
        if configs is not None and cfg not in configs:
            continue
        grouped[cfg].append(row)

    if configs is not None:
        ordered_configs = list(dict.fromkeys(configs))
    else:
        ordered_configs = sorted(
            grouped.keys(),
            key=lambda name: (_CONFIG_ORDER.get(name, len(_CONFIG_ORDER)), name),
        )

    rows = [_summarize_group(cfg, grouped[cfg]) for cfg in ordered_configs if grouped[cfg]]
    by_config = {item["config"]: item for item in rows}
    filtered_records = [row for cfg in ordered_configs for row in grouped[cfg]]
    overall = _summarize_group("ALL", filtered_records)

    return {
        "configs": by_config,
        "rows": rows,
        "overall": overall,
    }


def summarize_chain_jsonl(
    jsonl_path: str | Path,
    *,
    split_name: str | None = None,
    configs: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Load and summarize a chain JSONL log file."""
    records = load_chain_records(jsonl_path, split_name=split_name, configs=configs)
    return summarize_chain_logs(records, configs=configs)


def _extract_summary_rows(summary_or_records: Mapping[str, Any] | Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(summary_or_records, Mapping):
        if "rows" in summary_or_records and isinstance(summary_or_records["rows"], Sequence):
            return [dict(item) for item in summary_or_records["rows"]]
        if "configs" in summary_or_records and isinstance(summary_or_records["configs"], Mapping):
            return [dict(item) for item in summary_or_records["configs"].values()]
        raise ValueError("Unsupported summary mapping format")

    items = list(summary_or_records)
    if not items:
        return []
    if "n_total" in items[0] and "config" in items[0]:
        return [dict(item) for item in items]
    return summarize_chain_logs(items)["rows"]


def plot_chain_accuracy_cost(
    summary_or_records: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    output_path: str | Path = "chain_accuracy_vs_cost.png",
    *,
    title: str | None = None,
) -> dict[str, Any]:
    """Plot accuracy vs mean cost per chain config (Agg backend). Missing cost is never coerced to 0."""
    rows = _extract_summary_rows(summary_or_records)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    plotted: list[dict[str, Any]] = []
    skipped: list[str] = []
    for row in rows:
        cfg = str(row["config"])
        acc = _finite_number(row.get("accuracy"))
        cost = _finite_number(row.get("mean_cost_usd"))
        if acc is None or cost is None:
            skipped.append(cfg)
            continue
        plotted.append({"config": cfg, "accuracy": acc, "mean_cost_usd": cost})

    fig, ax = plt.subplots(figsize=(7.5, 4.8), dpi=150)
    if plotted:
        xs = [p["mean_cost_usd"] for p in plotted]
        ys = [p["accuracy"] for p in plotted]
        ax.scatter(xs, ys, s=90, color="#1f77b4", zorder=3)
        if len(plotted) > 1:
            ordered = sorted(plotted, key=lambda item: item["mean_cost_usd"])
            ax.plot(
                [item["mean_cost_usd"] for item in ordered],
                [item["accuracy"] for item in ordered],
                linestyle="--",
                color="#7f7f7f",
                alpha=0.7,
                zorder=2,
            )
        for item in plotted:
            ax.annotate(
                item["config"],
                (item["mean_cost_usd"], item["accuracy"]),
                textcoords="offset points",
                xytext=(6, 6),
                fontsize=9,
            )
        ax.set_ylim(-0.05, 1.05)
        ax.grid(True, linestyle=":", alpha=0.5)
    else:
        ax.text(
            0.5,
            0.5,
            "No configs with both finite accuracy and complete cost",
            ha="center",
            va="center",
            transform=ax.transAxes,
            fontsize=10,
            color="#555555",
        )
        ax.set_xlim(0.0, 1.0)
        ax.set_ylim(0.0, 1.0)

    ax.set_xlabel("Mean Cost per Question (USD)")
    ax.set_ylabel("Accuracy")
    ax.set_title(title or "Chain Accuracy vs Mean Cost (C0-C3)")
    fig.tight_layout()
    fig.savefig(out, format="png")
    plt.close(fig)

    return {
        "path": str(out),
        "plotted_configs": [item["config"] for item in plotted],
        "skipped_configs": skipped,
    }


def plot_verify_rounds_histogram(
    summary_or_records: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    output_path: str | Path = "chain_verify_rounds_hist.png",
    *,
    configs: Sequence[str] | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    """Plot verify_loops distribution per config (Agg backend)."""
    rows = _extract_summary_rows(summary_or_records)
    if configs is not None:
        allowed = set(configs)
        rows = [row for row in rows if row.get("config") in allowed]

    # JSON object keys become strings on disk. Normalize once, before bins AND lookup.
    normalized_rows = []
    for row in rows:
        distribution = row.get("verify_loops_distribution") or {}
        normalized = {}
        for key, count in distribution.items():
            if not (type(key) is int and key >= 0) and not (
                isinstance(key, str) and re.fullmatch(r"0|[1-9][0-9]*", key)
            ):
                raise ValueError(f"Invalid verify loop bin for {row['config']}: {key!r}")
            loop = int(key)
            if type(count) is not int or count < 0 or loop in normalized:
                raise ValueError(f"Invalid/duplicate verify loop count for {row['config']}")
            normalized[loop] = count
        normalized_rows.append({**row, "verify_loops_distribution": normalized})
    rows = normalized_rows

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    all_loops = sorted(
        {
            int(k)
            for row in rows
            for k in (row.get("verify_loops_distribution") or {}).keys()
        }
    )

    fig, ax = plt.subplots(figsize=(7.5, 4.8), dpi=150)
    total_samples = 0
    plotted_configs: list[str] = []

    if rows and all_loops:
        x_idx = np.arange(len(all_loops), dtype=float)
        n_cfg = len(rows)
        width = min(0.8 / max(n_cfg, 1), 0.35)
        for idx, row in enumerate(rows):
            dist = row.get("verify_loops_distribution") or {}
            counts = [int(dist.get(loop, 0)) for loop in all_loops]
            total_samples += sum(counts)
            plotted_configs.append(str(row["config"]))
            offset = (idx - (n_cfg - 1) / 2.0) * width
            ax.bar(x_idx + offset, counts, width=width, label=str(row["config"]))
        ax.set_xticks(x_idx)
        ax.set_xticklabels([str(loop) for loop in all_loops])
        ax.legend(title="Config")
        ax.grid(True, axis="y", linestyle=":", alpha=0.5)
    else:
        ax.text(
            0.5,
            0.5,
            "No verify_loops observations available",
            ha="center",
            va="center",
            transform=ax.transAxes,
            fontsize=10,
            color="#555555",
        )

    ax.set_xlabel("Verify Loops")
    ax.set_ylabel("Question Count")
    ax.set_title(title or "Distribution of Verify Rounds")
    fig.tight_layout()
    fig.savefig(out, format="png")
    plt.close(fig)

    return {
        "path": str(out),
        "configs": plotted_configs,
        "loop_bins": all_loops,
        "total_samples": total_samples,
    }


def export_tutor_scoring_sheet(
    samples: Sequence[Mapping[str, Any]],
    output_path: str | Path,
    *,
    fmt: str | None = None,
    modes: Sequence[str] = TUTOR_MODES,
) -> Path:
    """Create a blank human scoring sheet (JSONL or CSV) for Tutor modes (full/hint)."""
    out = Path(output_path)
    resolved_fmt = (fmt or out.suffix.lstrip(".")).lower()
    if resolved_fmt not in ("jsonl", "csv"):
        raise ValueError("fmt must be 'jsonl' or 'csv'")

    allowed_modes = set(modes)
    rows: list[dict[str, Any]] = []
    for sample in samples:
        qid = sample.get("id")
        if not isinstance(qid, str) or not qid.strip():
            raise ValueError("Each sample must have a non-empty string 'id'")
        mode = sample.get("mode") or sample.get("tutor_mode") or "full"
        if mode not in allowed_modes:
            raise ValueError(f"Invalid tutor mode {mode!r}; expected one of {sorted(allowed_modes)}")
        question = sample.get("question")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Sample {qid!r} must have a non-empty 'question'")
        response = sample.get("response") if sample.get("response") is not None else sample.get("final_text", "")
        gold = sample.get("gold_answer") or sample.get("answer") or sample.get("gold") or ""
        rows.append(
            {
                "id": qid,
                "mode": mode,
                "question": question,
                "response": str(response),
                "gold_answer": str(gold),
                "correctness": "" if resolved_fmt == "csv" else None,
                "clarity": "" if resolved_fmt == "csv" else None,
                "pedagogy": "" if resolved_fmt == "csv" else None,
                "natural_vi": "" if resolved_fmt == "csv" else None,
                "notes": "",
            }
        )

    out.parent.mkdir(parents=True, exist_ok=True)
    if resolved_fmt == "jsonl":
        with out.open("w", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    else:
        fieldnames = [
            "id",
            "mode",
            "question",
            "response",
            "gold_answer",
            "correctness",
            "clarity",
            "pedagogy",
            "natural_vi",
            "notes",
        ]
        with out.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
    return out


def build_llm_judge_prompt(
    question: str,
    response: str,
    *,
    mode: str = "full",
    gold_answer: str | None = None,
) -> str:
    """Build a structured 4-criterion (1-5) LLM-judge prompt for Vietnamese math tutoring."""
    if not isinstance(mode, str):
        raise ValueError("mode must be a string")
    if mode not in TUTOR_MODES:
        raise ValueError(f"mode must be one of {TUTOR_MODES}")
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string")
    if not isinstance(response, str) or not response.strip():
        raise ValueError("response must be a non-empty string")
    if gold_answer is not None and not isinstance(gold_answer, str):
        raise ValueError("gold_answer must be a string or None")

    mode_rule = (
        "Chế độ 'hint': câu trả lời chỉ được gợi mở từng bước và KHÔNG được làm lộ đáp án cuối cùng; "
        "nếu làm lộ đáp án cuối cùng thì phải trừ điểm pedagogy."
        if mode == "hint"
        else "Chế độ 'full': câu trả lời cần giải thích đầy đủ, rõ ràng và đi đến đáp án chính xác."
    )
    gold_block = f"\nĐáp án tham khảo (chỉ dùng để đối chiếu correctness): {gold_answer}\n" if gold_answer else ""

    return (
        "Bạn là giám khảo đánh giá chất lượng gia sư toán tiếng Việt.\n"
        f"Hãy chấm điểm câu trả lời theo thang số nguyên từ {RUBRIC_MIN_SCORE} đến {RUBRIC_MAX_SCORE} "
        "cho 4 tiêu chí sau:\n"
        "- correctness: Đúng (toán học)\n"
        "- clarity: Rõ ràng, mạch lạc\n"
        "- pedagogy: Sư phạm (gợi mở tư duy)\n"
        "- natural_vi: Tiếng Việt tự nhiên\n"
        f"{mode_rule}\n"
        f"{gold_block}\n"
        f"Đề bài:\n{question}\n\n"
        f"Câu trả lời cần chấm:\n{response}\n\n"
        "Chỉ trả về MỘT đối tượng JSON hợp lệ dạng:\n"
        '{"correctness": <1-5>, "clarity": <1-5>, "pedagogy": <1-5>, "natural_vi": <1-5>, "rationale": "<ngắn gọn>"}'
    )


def _extract_json_candidates(text: str) -> list[str]:
    stripped = text.strip()
    candidates: list[str] = []
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        candidates.append(fence.group(1))
    candidates.append(stripped)
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        candidates.append(stripped[start : end + 1])
    return candidates


def _validate_rubric_score(value: Any, criterion: str) -> int:
    if type(value) is not int:
        raise ValueError(f"Criterion {criterion!r} score must be an integer, got {value!r}")
    if value < RUBRIC_MIN_SCORE or value > RUBRIC_MAX_SCORE:
        raise ValueError(
            f"Criterion {criterion!r} score {value} out of range [{RUBRIC_MIN_SCORE}, {RUBRIC_MAX_SCORE}]"
        )
    return value


def parse_llm_judge_response(text: str) -> dict[str, Any]:
    """Parse and strictly validate LLM-judge JSON scores (all 4 criteria must be ints in 1..5)."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("LLM-judge response must be a non-empty string")

    parsed: dict[str, Any] | None = None
    for candidate in _extract_json_candidates(text):
        try:
            obj = json.loads(candidate, parse_constant=_invalid_json_constant)
        except ValueError:
            continue
        if isinstance(obj, dict):
            parsed = obj
            break

    if parsed is None:
        raise ValueError("Could not parse a valid JSON object from LLM-judge response")

    scores: dict[str, int] = {}
    for criterion in RUBRIC_CRITERIA:
        if criterion not in parsed:
            raise ValueError(f"Missing rubric criterion {criterion!r} in LLM-judge JSON")
        scores[criterion] = _validate_rubric_score(parsed[criterion], criterion)

    rationale = parsed.get("rationale")
    return {
        **scores,
        "scores": scores,
        "rationale": str(rationale) if rationale is not None else "",
    }


def _average_ranks(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="mergesort")
    sorted_vals = values[order]
    ranks = np.empty(len(values), dtype=float)
    i = 0
    while i < len(sorted_vals):
        j = i + 1
        while j < len(sorted_vals) and sorted_vals[j] == sorted_vals[i]:
            j += 1
        avg_rank = 0.5 * (i + j - 1) + 1.0
        ranks[order[i:j]] = avg_rank
        i = j
    return ranks


def pearson_corr(x: Sequence[int | float], y: Sequence[int | float]) -> float | None:
    """Compute Pearson correlation; returns None when n < 2 or variance is zero."""
    if len(x) != len(y):
        raise ValueError("x and y must have the same length")
    if len(x) < 2:
        return None
    ax = np.asarray(x, dtype=float)
    ay = np.asarray(y, dtype=float)
    if not (np.all(np.isfinite(ax)) and np.all(np.isfinite(ay))):
        raise ValueError("x and y must contain only finite numbers")
    dx = ax - ax.mean()
    dy = ay - ay.mean()
    denom = math.sqrt(float(np.sum(dx * dx)) * float(np.sum(dy * dy)))
    if denom == 0.0:
        return None
    return float(np.sum(dx * dy) / denom)


def spearman_corr(x: Sequence[int | float], y: Sequence[int | float]) -> float | None:
    """Compute Spearman rank correlation with average tie-breaking."""
    if len(x) != len(y):
        raise ValueError("x and y must have the same length")
    if len(x) < 2:
        return None
    ax = np.asarray(x, dtype=float)
    ay = np.asarray(y, dtype=float)
    if not (np.all(np.isfinite(ax)) and np.all(np.isfinite(ay))):
        raise ValueError("x and y must contain only finite numbers")
    return pearson_corr(_average_ranks(ax), _average_ranks(ay))


def quadratic_weighted_kappa(
    y_true: Sequence[int],
    y_pred: Sequence[int],
    *,
    min_rating: int = RUBRIC_MIN_SCORE,
    max_rating: int = RUBRIC_MAX_SCORE,
) -> float | None:
    """Compute Quadratic Weighted Kappa (QWK) on integer ratings in [min_rating, max_rating]."""
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have the same length")
    n = len(y_true)
    if n == 0:
        return None
    k = max_rating - min_rating + 1
    if k < 2:
        raise ValueError("Rating scale must have at least 2 levels")

    obs = np.zeros((k, k), dtype=float)
    for a, b in zip(y_true, y_pred):
        if type(a) is not int or type(b) is not int:
            raise ValueError("Ratings must be integers")
        if not (min_rating <= a <= max_rating and min_rating <= b <= max_rating):
            raise ValueError(f"Ratings must be in [{min_rating}, {max_rating}]")
        obs[a - min_rating, b - min_rating] += 1.0

    hist_a = obs.sum(axis=1)
    hist_b = obs.sum(axis=0)
    expected = np.outer(hist_a, hist_b) / float(n)

    grid = np.arange(k, dtype=float)
    weights = ((grid[:, None] - grid[None, :]) ** 2) / float((k - 1) ** 2)

    denom = float(np.sum(weights * expected))
    num = float(np.sum(weights * obs))
    if denom == 0.0:
        return 1.0 if num == 0.0 else 0.0
    return 1.0 - (num / denom)


def _pair_score_records(
    human_scores: Sequence[Mapping[str, Any]],
    judge_scores: Sequence[Mapping[str, Any]],
    *,
    id_key: str,
    mode_key: str,
) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
    """Require a bijection of explicit (string ID, Tutor mode) identities.

    Never infer identity from position, coerce IDs, or mutate input records.
    """
    def index_records(
        rows: Sequence[Mapping[str, Any]], side: str,
    ) -> dict[tuple[str, str], Mapping[str, Any]]:
        indexed: dict[tuple[str, str], Mapping[str, Any]] = {}
        for position, row in enumerate(rows):
            if not isinstance(row, Mapping):
                raise ValueError(f"Invalid {side} score record at position {position}: expected mapping")
            sample_id = row.get(id_key)
            mode = row.get(mode_key)
            if not isinstance(sample_id, str) or not sample_id.strip():
                raise ValueError(f"Invalid {side} {id_key!r} at position {position}: expected non-empty string")
            if not isinstance(mode, str) or mode not in TUTOR_MODES:
                raise ValueError(f"Invalid {side} {mode_key!r} at position {position}: expected one of {TUTOR_MODES}")
            key = (sample_id, mode)
            if key in indexed:
                raise ValueError(f"Duplicate {side} score key: {key!r}")
            indexed[key] = row
        return indexed

    human_by_key = index_records(human_scores, "human")
    judge_by_key = index_records(judge_scores, "judge")
    missing = human_by_key.keys() - judge_by_key.keys()
    extra = judge_by_key.keys() - human_by_key.keys()
    if missing or extra:
        raise ValueError(
            f"Score key sets differ: missing judge keys={sorted(missing)!r}; "
            f"extra judge keys={sorted(extra)!r}"
        )
    # Canonical order also makes floating-point aggregation permutation invariant.
    return [(human_by_key[key], judge_by_key[key]) for key in sorted(human_by_key)]


def _agreement_stats(h_vals: list[int], j_vals: list[int]) -> dict[str, Any]:
    n = len(h_vals)
    return {
        "n_pairs": n,
        "spearman": spearman_corr(h_vals, j_vals),
        "pearson": pearson_corr(h_vals, j_vals),
        "qwk": quadratic_weighted_kappa(h_vals, j_vals),
        "exact_agreement": (sum(a == b for a, b in zip(h_vals, j_vals)) / n) if n else None,
        "within_one_agreement": (sum(abs(a - b) <= 1 for a, b in zip(h_vals, j_vals)) / n) if n else None,
        "mae": (sum(abs(a - b) for a, b in zip(h_vals, j_vals)) / n) if n else None,
    }


def compute_judge_agreement(
    human_scores: Sequence[Mapping[str, Any]],
    judge_scores: Sequence[Mapping[str, Any]],
    *,
    criteria: Sequence[str] = RUBRIC_CRITERIA,
    id_key: str = "id",
    mode_key: str = "mode",
) -> dict[str, Any]:
    """Compute agreement with bias note; require identical unique (id, mode) keys.

    Every ID must be a non-blank string (preserved verbatim) and every mode
    must be full/hint. Missing metadata never enables positional matching.
    Empty inputs are allowed; undefined correlations remain None.
    """
    pairs = _pair_score_records(human_scores, judge_scores, id_key=id_key, mode_key=mode_key)
    by_criterion: dict[str, dict[str, Any]] = {}
    pooled_h: list[int] = []
    pooled_j: list[int] = []

    for criterion in criteria:
        h_vals: list[int] = []
        j_vals: list[int] = []
        for h_row, j_row in pairs:
            if criterion not in h_row or criterion not in j_row:
                raise ValueError(f"Missing criterion {criterion!r} in paired score records")
            h_score = _validate_rubric_score(h_row[criterion], criterion)
            j_score = _validate_rubric_score(j_row[criterion], criterion)
            h_vals.append(h_score)
            j_vals.append(j_score)
        pooled_h.extend(h_vals)
        pooled_j.extend(j_vals)
        by_criterion[criterion] = _agreement_stats(h_vals, j_vals)

    return {
        "n_samples": len(pairs),
        "by_criterion": by_criterion,
        "overall": _agreement_stats(pooled_h, pooled_j),
        "same_family_bias_note": SAME_FAMILY_BIAS_NOTE,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Summarize Week 5 chain JSONL logs offline.")
    parser.add_argument("--records-jsonl", type=Path, required=True, help="Path to run_chains JSONL log")
    parser.add_argument("--split", default=None, help="Optional split filter (e.g., val)")
    parser.add_argument("--output-dir", type=Path, default=None, help="Optional dir to write PNG plots")
    args = parser.parse_args(argv)

    summary = summarize_chain_jsonl(args.records_jsonl, split_name=args.split)
    payload: dict[str, Any] = {"summary": summary}
    if args.output_dir is not None:
        out_dir = Path(args.output_dir)
        payload["plots"] = {
            "accuracy_vs_cost": plot_chain_accuracy_cost(
                summary, out_dir / "chain_accuracy_vs_cost.png"
            ),
            "verify_rounds_hist": plot_verify_rounds_histogram(
                summary, out_dir / "chain_verify_rounds_hist.png"
            ),
        }
    print(json.dumps(payload, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
