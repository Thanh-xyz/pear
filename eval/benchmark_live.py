"""Week 6 benchmark with an injected requester and offline analysis tools.

The requester selects the proxy policy by config name and returns flat telemetry
with sanitized error codes. Only the question should be forwarded to the proxy.
Use a single writer per JSONL file and keep the file across resumptions.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import contextmanager
from numbers import Real
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import answer_extract, metrics

BENCHMARK_CONFIGS = {
    "always_pro": {"model": "pro", "mode": "full"},
    "always_flash": {"model": "flash", "mode": "full"},
    "router_main": {"model": "auto", "mode": "full"},
    "router_chain": {"model": "auto", "mode": "full"},
    "router_chain_cache": {"model": "auto", "mode": "full"},
    "cascade": {"model": "auto", "mode": "full"},
}
TIERS = ("local", "flash", "pro")
VALID_SPLITS = ("train", "val", "test")
TELEMETRY = ("tier", "cached", "cost_usd", "tokens_in", "tokens_out", "router_ms")
_GOLD_KEYS = frozenset({"answer", "gold", "gold_answer", "solution", "reference", "target"})
_OUTCOME_KEYS = frozenset({"answer_text", "correct", "error", "latency_ms"})


def _guard_split(split_name: str, confirm_live_test: bool) -> None:
    if split_name not in VALID_SPLITS:
        raise ValueError(f"split_name must be one of {VALID_SPLITS}, got {split_name!r}")
    if split_name == "test" and confirm_live_test is not True:
        raise PermissionError("Live benchmark on 'test' split requires explicit confirm_live_test=True")


def _required_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected a non-empty string for {name}")
    return value


def _read_log(
    path: Path,
    config_name: str,
    *,
    split_name: str | None = None,
    confirm_live_test: bool = False,
) -> tuple[list[dict[str, Any]], str]:
    """Reject corrupt, duplicate, or incomplete checkpoints before making any new requests."""
    if split_name is not None:
        _guard_split(split_name, confirm_live_test)
    records = []
    seen_ids: set[str] = set()
    separator = ""
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            separator = "" if line.endswith("\n") else "\n"
            if not line.strip():
                continue
            record = json.loads(line)
            if not isinstance(record, dict):
                raise ValueError("Checkpoint line must be a JSON object")
            if record.get("config_name") != config_name:
                continue
            rec_split = record.get("split")
            if rec_split not in VALID_SPLITS:
                raise ValueError(f"Checkpoint record has invalid or missing split: {rec_split!r}")
            if split_name is not None and rec_split != split_name:
                continue
            _guard_split(rec_split, confirm_live_test)
            rec_id = _required_text(record.get("id"), "id")
            if not any(key in record for key in _OUTCOME_KEYS):
                raise ValueError(f"Checkpoint record for id={rec_id!r} is missing outcome fields")
            if rec_id in seen_ids:
                raise ValueError(f"Duplicate id {rec_id!r} in checkpoint for config={config_name!r}, split={rec_split!r}")
            seen_ids.add(rec_id)
            records.append(record)
    return records, separator


def _default_grade(text: str, gold: str, answer_type: str | None) -> bool | None:
    if text.strip() == gold.strip():
        return True
    if answer_type:
        return answer_extract.grade(text, gold, answer_type)[1]
    return (answer_extract.extract_final(text) or text.strip()) == gold.strip()


def run_live_benchmark(
    rows: Sequence[Mapping[str, Any]],
    config_name: str,
    output_jsonl: str | Path,
    requester: Callable[[Mapping[str, Any], str], dict[str, Any]],
    grader: Callable[[str, str], bool | None] | None = None,
    split_name: str = "val",
    confirm_live_test: bool = False,
    max_questions: int | None = None,
) -> list[dict[str, Any]]:
    """Append at most max_questions new IDs. Recorded errors are never retried."""
    _guard_split(split_name, confirm_live_test)
    if config_name not in BENCHMARK_CONFIGS:
        raise ValueError(f"Unknown benchmark configuration: {config_name}")
    if max_questions is not None and (type(max_questions) is not int or max_questions < 0):
        raise ValueError("max_questions must be a nonnegative integer")

    path = Path(output_jsonl)
    records, separator = (
        _read_log(path, config_name, split_name=split_name, confirm_live_test=confirm_live_test)
        if path.exists()
        else ([], "")
    )
    seen = {record["id"] for record in records}
    pending = []
    for row in rows:
        question_id = _required_text(row.get("id"), "id")
        row_split = row.get("split", split_name)
        _guard_split(row_split, confirm_live_test)
        if row_split != split_name:
            raise ValueError("Row split does not match split_name")
        if question_id in seen:
            continue
        if len(pending) == max_questions:
            break
        _required_text(row.get("question"), "question")
        gold = _required_text(row.get("answer") or row.get("gold"), "answer/gold")
        safe_row = {k: v for k, v in row.items() if k not in _GOLD_KEYS}
        pending.append((safe_row, row.get("answer_type"), question_id, gold))
        seen.add(question_id)

    if not pending:
        return records
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        for safe_row, answer_type, question_id, gold in pending:
            started = time.perf_counter()
            try:
                response = requester(safe_row, config_name) or {}
            except Exception as exc:  # noqa: BLE001
                response = {"error": type(exc).__name__}
            latency_ms = (time.perf_counter() - started) * 1000
            if not isinstance(response, Mapping):
                response = {"error": "invalid_response_type"}
            text = response.get("answer_text", response.get("answer"))
            error = response.get("error")
            correct = None
            if not isinstance(text, str) or not text.strip():
                error = error or "missing_answer"
            elif not error:
                try:
                    correct = (
                        grader(text, gold)
                        if grader is not None
                        else _default_grade(text, gold, answer_type)
                    )
                except Exception as exc:  # noqa: BLE001
                    error = f"grader_{type(exc).__name__}"
                    correct = None
            record = {
                "id": question_id, "config_name": config_name, "split": split_name,
                "answer_text": text if isinstance(text, str) else None,
                "correct": correct, "error": str(error) if error is not None else None,
                "latency_ms": latency_ms,
                **{name: response.get(name) for name in TELEMETRY},
            }
            try:
                serialized = json.dumps(record, ensure_ascii=False, allow_nan=False)
            except (TypeError, ValueError):
                record = {
                    "id": question_id, "config_name": config_name, "split": split_name,
                    "answer_text": text if isinstance(text, str) else None,
                    "correct": None,
                    "error": record["error"] or "serialization_error",
                    "latency_ms": latency_ms,
                    **dict.fromkeys(TELEMETRY, None),
                }
                serialized = json.dumps(record, ensure_ascii=False, allow_nan=False)
            stream.write(separator + serialized + "\n")
            stream.flush()
            separator = ""
            records.append(record)
    return records


def _missing_scalar(value: Any) -> bool:
    """Only scalar null/NA values are missing, not containers or text."""
    return value is None or value is pd.NA or (
        isinstance(value, Real) and not isinstance(value, (bool, np.bool_))
        and math.isnan(value)
    )


def _finite_number(value: Any, *, allow_bool: bool = False) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return allow_bool
    if not isinstance(value, Real):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def _observations(values, *, boolean: bool = False) -> list:
    """Reject malformed observations; preserve missingness rather than coerce to 0."""
    known = []
    for value in values:
        if _missing_scalar(value):
            continue
        valid = (isinstance(value, (bool, np.bool_)) if boolean else
                 _finite_number(value) and value >= 0)
        if not valid:
            raise ValueError("Expected boolean or missing" if boolean else
                             "Expected finite nonnegative numeric observation or missing")
        known.append(bool(value) if boolean else float(value))
    return known


def bootstrap_ci(
    values, *, stat_fn: Callable, n_bootstrap: int = 1000, seed: int = 42, alpha: float = 0.05,
) -> tuple[float | None, float | None]:
    """Seeded percentile CI; reject invalid inputs, return unknown for undefined statistics.

    Finite real observations (including booleans for accuracy) and scalar missing
    values are accepted. Every statistic and both endpoints must be finite scalars.
    """
    if type(n_bootstrap) is not int or n_bootstrap < 1:
        raise ValueError("n_bootstrap must be a positive integer")
    if not _finite_number(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must lie in (0, 1)")
    known_list = []
    for value in values:
        if _missing_scalar(value):
            continue
        if not _finite_number(value, allow_bool=True):
            raise ValueError("bootstrap observations must be finite real scalars or missing")
        known_list.append(value)
    if not known_list:
        return None, None
    known = np.asarray(known_list, dtype=float)
    if not _finite_number(stat_fn(known)):
        return None, None
    rng = np.random.default_rng(seed)
    estimates = []
    for _ in range(n_bootstrap):
        estimate = stat_fn(rng.choice(known, size=len(known), replace=True))
        if not _finite_number(estimate):
            return None, None
        estimates.append(estimate)
    low, high = np.quantile(estimates, [alpha / 2, 1 - alpha / 2])
    if not _finite_number(low) or not _finite_number(high):
        return None, None
    return float(low), float(high)


def summarize_config_records(
    records: Sequence[Mapping[str, Any]], *, config_name: str, n_bootstrap: int = 1000, seed: int = 42,
) -> dict[str, Any]:
    """Summarize one config; reject invalid typed/range values, never coerce them.

    Correct/cached accept only booleans or scalar missing values, even on error
    rows. Cost/latency accept finite nonnegative reals (not booleans). Error rows
    stay ungraded. Missing costs invalidate total/CI, not the known subtotal.
    Latency/cache coverage counts use all selected rows, not just graded rows.
    """
    selected = [row for row in records if row.get("config_name", config_name) == config_name]
    total = len(selected)
    errors = [bool(row.get("error")) or ("answer_text" in row and not (row["answer_text"] or "").strip())
              for row in selected]
    for row in selected:
        _observations([row.get("correct")], boolean=True)
    graded = _observations([row.get("correct") for row, failed in zip(selected, errors)
                            if not failed], boolean=True)
    costs = [row.get("cost_usd") for row in selected]
    known_costs = _observations(costs)
    latencies = _observations([row.get("latency_ms") for row in selected])
    accuracy = metrics.accuracy(graded)
    known_cost = metrics.total_cost(known_costs)
    if known_cost is not None and not _finite_number(known_cost):
        raise ValueError("Cost subtotal is not finite")
    total_cost = known_cost if len(known_costs) == total else None
    acc_low, acc_high = bootstrap_ci(graded, stat_fn=np.mean, n_bootstrap=n_bootstrap, seed=seed)
    cost_low, cost_high = (None, None)
    if total_cost is not None:
        cost_low, cost_high = bootstrap_ci(costs, stat_fn=np.sum, n_bootstrap=n_bootstrap, seed=seed)
    counts = {tier: sum(row.get("tier") == tier for row in selected) for tier in TIERS}
    cached = _observations([row.get("cached") for row in selected], boolean=True)
    p50, p95 = metrics.latency_p50(latencies), metrics.latency_p95(latencies)
    if any(value is not None and not _finite_number(value) for value in (p50, p95)):
        raise ValueError("Latency quantile is not finite")
    return {
        "config_name": config_name, "n_total": total, "n_graded": len(graded), "n_error": sum(errors),
        "accuracy": accuracy, "accuracy_ci95_low": acc_low, "accuracy_ci95_high": acc_high,
        "total_cost_usd": total_cost, "known_cost_usd": known_cost,
        "unknown_cost_count": total - len(known_costs), "cost_ci95_low": cost_low, "cost_ci95_high": cost_high,
        "latency_ms_p50": p50, "latency_ms_p95": p95,
        "n_latency_known": len(latencies), "unknown_latency_count": total - len(latencies),
        "n_cache_known": len(cached), "unknown_cache_count": total - len(cached),
        "tier_counts": counts,
        **{f"tier_pct_{tier}": 100 * count / total if total else None for tier, count in counts.items()},
        "cache_hit_rate": sum(cached) / len(cached) if cached else None,
    }


def _p50_ms(summary: Mapping[str, Any]) -> float | None:
    for key in ("latency_ms_p50", "latency_p50_ms"):
        if key in summary:
            return summary[key]
    seconds = summary.get("replay_plus_router_p50_s", summary.get("latency_p50_s"))
    return seconds * 1000 if pd.notna(seconds) else None


def compare_sim_vs_live(
    sim_summary: Mapping[str, Mapping[str, Any]], live_summary: Mapping[str, Mapping[str, Any]],
) -> pd.DataFrame:
    """Compute live minus simulation, converting replay plus router seconds to ms."""
    fields = ("accuracy", "cost_usd", "latency_p50_ms")
    columns = ["config_name"] + [f"{side}_{field}" for field in fields for side in ("sim", "live", "delta")]
    comparisons = []
    for name in sorted(sim_summary.keys() & live_summary.keys()):
        comparison = {"config_name": name}
        for side, summary in (("sim", sim_summary[name]), ("live", live_summary[name])):
            comparison[f"{side}_accuracy"] = summary.get("accuracy")
            comparison[f"{side}_cost_usd"] = summary.get("total_cost_usd", summary.get("cost_usd"))
            comparison[f"{side}_latency_p50_ms"] = _p50_ms(summary)
        for field in fields:
            sim, live = comparison[f"sim_{field}"], comparison[f"live_{field}"]
            comparison[f"delta_{field}"] = live - sim if pd.notna(sim) and pd.notna(live) else None
        comparisons.append(comparison)
    return pd.DataFrame(comparisons, columns=columns)


@contextmanager
def _figure(path: Path):
    figure, axis = plt.subplots(figsize=(9, 5), constrained_layout=True)
    try:
        axis.set_axisbelow(True)
        axis.grid(axis="y", alpha=0.25)
        yield axis
        figure.savefig(path, dpi=150)
    finally:
        plt.close(figure)


def _error_bar(row: Mapping[str, Any], metric: str, center: float):
    low, high = row.get(f"{metric}_ci95_low"), row.get(f"{metric}_ci95_high")
    if pd.notna(low) and pd.notna(high) and low <= center <= high:
        return [[center - low], [high - center]]
    return None


def plot_live_benchmark_figures(summary_df: pd.DataFrame, out_dir: str | Path) -> dict[str, Path]:
    """Save the three final charts. Unknown cost or accuracy omits the Pareto point."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    paths = {name: directory / f"{name}.png" for name in ("pareto_final", "latency_final", "tier_distribution")}
    labels = summary_df.get("config_name", summary_df.get("config", summary_df.index)).tolist()
    positions = np.arange(len(labels))

    def column(name):
        if name not in summary_df:
            return np.full(len(labels), np.nan)
        return summary_df[name].to_numpy(dtype=float, na_value=np.nan)

    with _figure(paths["pareto_final"]) as axis:
        for label, row in zip(labels, summary_df.to_dict("records")):
            cost, accuracy = row.get("total_cost_usd"), row.get("accuracy")
            if pd.isna(cost) or pd.isna(accuracy):
                continue
            axis.errorbar(cost, accuracy, xerr=_error_bar(row, "cost", cost),
                          yerr=_error_bar(row, "accuracy", accuracy), fmt="o", capsize=4, label=label)
        axis.set(title="Cost vs accuracy", xlabel="Total cost (USD)", ylabel="Accuracy")
        if axis.has_data():
            axis.legend()
        else:
            axis.text(0.5, 0.5, "No paired cost and accuracy observations", ha="center", transform=axis.transAxes)

    with _figure(paths["latency_final"]) as axis:
        axis.bar(positions - 0.2, column("latency_ms_p50"), width=0.4, label="p50")
        axis.bar(positions + 0.2, column("latency_ms_p95"), width=0.4, label="p95")
        axis.set(title="End-to-end wall-clock latency", ylabel="Latency (ms)")
        axis.set_xticks(positions, labels, rotation=20, ha="right")
        axis.legend()

    with _figure(paths["tier_distribution"]) as axis:
        bottom = np.zeros(len(labels))
        for tier in TIERS:
            shares = column(f"tier_pct_{tier}")
            heights = np.where(np.isfinite(shares), shares, 0.0)
            axis.bar(positions, heights, bottom=bottom, label=tier)
            bottom = bottom + heights
        axis.set(title="Tier distribution", ylabel="Requests (%)", ylim=(0, 100))
        axis.set_xticks(positions, labels, rotation=20, ha="right")
        axis.legend(loc="upper left", bbox_to_anchor=(1, 1))
    return paths


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a benchmark plan or summarize a saved JSONL offline.")
    parser.add_argument("--config", choices=BENCHMARK_CONFIGS, default="router_main")
    parser.add_argument("--split", choices=("train", "val", "test"), default="val")
    parser.add_argument("--confirm-live-test", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Check the configuration and split guard (default)")
    mode.add_argument("--records-jsonl", type=Path, help="Summarize recorded requests for this config and split")
    args = parser.parse_args(argv)
    try:
        _guard_split(args.split, args.confirm_live_test)
        if args.records_jsonl:
            records, _ = _read_log(
                args.records_jsonl,
                args.config,
                split_name=args.split,
                confirm_live_test=args.confirm_live_test,
            )
            result = summarize_config_records(records, config_name=args.config)
        else:
            result = {"dry_run": True, "config_name": args.config, **BENCHMARK_CONFIGS[args.config]}
    except (PermissionError, OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({"split": args.split, **result}, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
