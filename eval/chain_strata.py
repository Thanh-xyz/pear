"""Offline descriptive chain summaries, isolated by split, mode and config."""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from eval.chain_eval import load_chain_records, summarize_chain_logs
from src.chains.chain import CHAIN_CONFIGS


def _validate_selectors(split_name: str | None, configs: Sequence[str] | None) -> None:
    """Reject invalid selectors before consuming or validating any records."""
    if split_name is not None and (
        not isinstance(split_name, str) or not split_name.strip()
    ):
        raise ValueError("split_name must be None or a non-blank string")
    if configs is None:
        return
    if isinstance(configs, (str, bytes, bytearray, Mapping)) or not isinstance(configs, Sequence):
        raise ValueError("configs must be None or a non-string Sequence of chain config names")
    for config in configs:
        if not isinstance(config, str) or not config.strip():
            raise ValueError("configs entries must be non-blank strings naming known chain configs")
        if config not in CHAIN_CONFIGS:
            raise ValueError("configs must contain known chain configs")


def summarize_chain_strata(
    records: Sequence[Mapping[str, Any]], *,
    split_name: str | None = None,
    configs: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Validate ALL records publicly before selecting or partitioning them.

    Mode aliases normalize exactly as in chain_eval. Missing/null modes share
    a None stratum, never the full stratum. There is deliberately no pooled
    overall accuracy/cost and no paired comparison or confidence interval.
    """
    _validate_selectors(split_name, configs)
    records = list(records)
    summarize_chain_logs(records)  # Includes global duplicate/schema checks.
    selected_configs = set(configs) if configs is not None else None
    groups: dict[tuple, list[Mapping[str, Any]]] = defaultdict(list)
    for row in records:
        if split_name is not None and row["split"] != split_name:
            continue
        if selected_configs is not None and row["config"] not in selected_configs:
            continue
        key = (row["split"], row.get("tutor_mode", row.get("mode")), row["config"])
        groups[key].append(row)

    rows = []
    config_order = {name: i for i, name in enumerate(CHAIN_CONFIGS)}
    order = lambda k: (k[0], k[1] or "", config_order[k[2]])
    for (split, mode, config) in sorted(groups, key=order):
        # Unique verbatim IDs within a stratum give deterministic summation
        # order, including for floating-point telemetry, under permutations.
        group = sorted(groups[(split, mode, config)], key=lambda r: r["id"])
        result = dict(summarize_chain_logs(group)["configs"][config])
        n = len(group)
        n_cost = sum(r.get("cost_usd") is not None for r in group)
        n_latency = sum(r.get("latency_s") is not None for r in group)
        result.update({
            "split": split, "mode": mode,
            "n_cost_known": n_cost, "cost_coverage": n_cost / n,
            "n_latency_known": n_latency,
            "unknown_latency_count": n - n_latency,
            "latency_coverage": n_latency / n,
            "label3_valid": sum(r.get("label") == 3 and not r.get("error") for r in group),
            "label3_error": sum(r.get("label") == 3 and bool(r.get("error")) for r in group),
            "n_label_unknown": sum("label" not in r for r in group),
        })
        rows.append(result)
    return {
        "n_input": len(records),
        "n_selected": sum(r["n_total"] for r in rows),
        "n_strata": len(rows), "rows": rows,
        "definitions": {
            "stratum": "(split, normalized tutor_mode/mode, config); absent/null mode is null, not full",
            "selection": "all input validated before split/config selection; no implicit held-out selection",
            "accuracy": "correct true / n_graded; errors and ungraded responses are not wrong grades",
            "coverage": "known measurements / n_total, including errors; zero measurements are known",
            "cost": "total_cost_usd is null if any cost unknown; known_cost_usd is a partial sum, not total",
            "latency": "p50/p95 over known latencies only; see n_latency_known and latency_coverage",
            "label3": "explicit label 3 only; rescue_rate denominator label3_total; rescue_rate_graded denominator label3_graded",
            "scope": "descriptive strata only; no pooled accuracy/cost, paired delta, CI or inferred difficulty",
        },
    }


def summarize_chain_strata_jsonl(
    path: str | Path, *, split_name: str | None = None,
    configs: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Read existing JSONL strictly, with no model calls or held-out execution."""
    _validate_selectors(split_name, configs)
    return summarize_chain_strata(load_chain_records(path), split_name=split_name, configs=configs)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path)
    parser.add_argument("--split", dest="split_name")
    parser.add_argument("--config", choices=CHAIN_CONFIGS, action="append", dest="configs")
    args = parser.parse_args(argv)
    print(json.dumps(summarize_chain_strata_jsonl(
        args.logs, split_name=args.split_name, configs=args.configs,
    ), ensure_ascii=False, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
