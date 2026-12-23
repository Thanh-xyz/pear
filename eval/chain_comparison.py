"""Offline, identity-paired chain comparisons; never subtract marginal accuracies."""
from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import fmean, mean
from typing import Any

from eval.chain_eval import load_chain_records, summarize_chain_logs
from src.chains.chain import CHAIN_CONFIGS


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _finite_mean(values: Sequence[int | float]) -> float:
    """Average nonempty validated finite values without overflowing their sum."""
    try:
        return fmean(values)
    except OverflowError:
        # fsum inside fmean can overflow before division, even for cancelling
        # deltas. mean uses exact integer ratios, retaining tiny residuals too.
        # Keep fmean's existing rounding on the ordinary, non-overflow path.
        return float(mean(values))


def _outcomes(pairs: list[dict[str, Any]]) -> dict[str, Any]:
    graded = [p for p in pairs if p["status"] == "graded"]
    counts = {name: 0 for name in (
        "both_correct", "left_only_correct", "right_only_correct", "both_wrong"
    )}
    for pair in graded:
        counts[pair["outcome"]] += 1
    n = len(graded)
    return {
        "n_matched": len(pairs), "n_pair_graded": n,
        "n_error": sum(p["status"] == "error" for p in pairs),
        "n_unknown": sum(p["status"] == "unknown" for p in pairs),
        **counts,
        "left_accuracy": _ratio(counts["both_correct"] + counts["left_only_correct"], n),
        "right_accuracy": _ratio(counts["both_correct"] + counts["right_only_correct"], n),
        "delta_accuracy": _ratio(counts["right_only_correct"] - counts["left_only_correct"], n),
    }


def compare_chain_logs(
    records: Sequence[Mapping[str, Any]], *, left_config: str, right_config: str,
) -> dict[str, Any]:
    """Compare two explicit configs on (split, verbatim ID, normalized mode).

    Public evaluator validation applies to ALL supplied records, before selection.
    Mode aliases normalize to one key; missing/null mode stays None (not 'full').
    Delta direction is right minus left. See examples/chain_comparison_README.md.
    """
    if left_config not in CHAIN_CONFIGS or right_config not in CHAIN_CONFIGS:
        raise ValueError("left_config and right_config must be known chain configs")
    if left_config == right_config:
        raise ValueError("left_config and right_config must differ")
    summarize_chain_logs(records)  # Public validation: schema, outcomes, telemetry, duplicates.
    indexes: dict[str, dict[tuple, Mapping[str, Any]]] = {left_config: {}, right_config: {}}
    for row in records:
        if row["config"] in indexes:
            key = (row["split"], row["id"], row.get("tutor_mode", row.get("mode")))
            indexes[row["config"]][key] = row
    left, right = indexes[left_config], indexes[right_config]
    order = lambda key: (key[0], key[1], key[2] or "")
    pairs = []
    for key in sorted(left.keys() & right.keys(), key=order):
        a, b = left[key], right[key]
        if "label" in a and "label" in b and a["label"] != b["label"]:
            raise ValueError(f"conflicting label metadata for {key!r}")
        error = bool(a.get("error") or b.get("error"))
        graded = not error and type(a.get("correct")) is bool and type(b.get("correct")) is bool
        outcome = None
        if graded:
            outcome = ("both_correct" if a["correct"] and b["correct"] else
                       "left_only_correct" if a["correct"] else
                       "right_only_correct" if b["correct"] else "both_wrong")
        pair = {
            "split": key[0], "id": key[1], "mode": key[2],
            "left_label": a.get("label"), "right_label": b.get("label"),
            "left_correct": a.get("correct"), "right_correct": b.get("correct"),
            "left_error": bool(a.get("error")), "right_error": bool(b.get("error")),
            "status": "error" if error else "graded" if graded else "unknown",
            "outcome": outcome,
        }
        for field in ("cost_usd", "latency_s"):
            x, y = a.get(field), b.get(field)
            pair[f"left_{field}"] = x
            pair[f"right_{field}"] = y
            pair[f"delta_{field}"] = y - x if x is not None and y is not None else None
        pairs.append(pair)
    stats = _outcomes(pairs)
    telemetry = {}
    for field in ("cost_usd", "latency_s"):
        known = [p for p in pairs if p[f"delta_{field}"] is not None]
        telemetry[field] = {
            "n_pair_measured": len(known), "n_missing": len(pairs) - len(known),
            "coverage": _ratio(len(known), len(pairs)),
            "left_mean": _finite_mean([p[f"left_{field}"] for p in known]) if known else None,
            "right_mean": _finite_mean([p[f"right_{field}"] for p in known]) if known else None,
            "mean_delta": _finite_mean([p[f"delta_{field}"] for p in known]) if known else None,
        }
    label3_pairs = [p for p in pairs if p["left_label"] == p["right_label"] == 3]
    label3 = _outcomes(label3_pairs)
    label3.update({
        "n_label_metadata_unknown": sum(p["left_label"] is None or p["right_label"] is None for p in pairs),
        "left_rescue_count": sum(p["status"] == "graded" and p["left_correct"] for p in label3_pairs),
        "right_rescue_count": sum(p["status"] == "graded" and p["right_correct"] for p in label3_pairs),
        "incremental_right_rescues": label3["right_only_correct"],
        "lost_left_rescues": label3["left_only_correct"],
    })
    def identities(keys):
        return [{"split": k[0], "id": k[1], "mode": k[2]} for k in sorted(keys, key=order)]

    return {
        "left_config": left_config, "right_config": right_config,
        "n_left": len(left), "n_right": len(right),
        "n_left_only": len(left.keys() - right.keys()),
        "n_right_only": len(right.keys() - left.keys()),
        **stats,
        "left_match_coverage": _ratio(len(pairs), len(left)),
        "right_match_coverage": _ratio(len(pairs), len(right)),
        "label3": label3, "telemetry": telemetry,
        "left_only": identities(left.keys() - right.keys()),
        "right_only": identities(right.keys() - left.keys()), "pairs": pairs,
        "definitions": {
            "identity": "(split, verbatim id, tutor_mode/mode); absent/null mode is None, not full",
            "partition": "n_matched = n_pair_graded + n_error + n_unknown; counts are pairs",
            "error": "matched pair with an error on either side; takes precedence over unknown",
            "unknown": "matched non-error pair missing either boolean correct grade",
            "accuracy_denominator": "n_pair_graded only; routing label metadata is not a correctness grade",
            "delta": "right minus left, on the same paired subset; no unpaired accuracy subtraction",
            "label3": "both explicit labels equal 3; rescue counts/rates use its n_pair_graded only; accuracy fields are rescue rates",
            "telemetry": "each field uses matched pairs with both measurements, including error/unknown outcomes; coverage denominator n_matched",
        },
    }


def compare_chain_jsonl(
    path: str | Path, *, left_config: str, right_config: str,
) -> dict[str, Any]:
    """Read existing logs with the established strict JSONL loader, offline."""
    return compare_chain_logs(load_chain_records(path), left_config=left_config, right_config=right_config)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path)
    parser.add_argument("--left", required=True, choices=CHAIN_CONFIGS)
    parser.add_argument("--right", required=True, choices=CHAIN_CONFIGS)
    args = parser.parse_args(argv)
    print(json.dumps(compare_chain_jsonl(args.logs, left_config=args.left, right_config=args.right),
                     ensure_ascii=False, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
