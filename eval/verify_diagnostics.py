"""Offline association of logged Verify verdicts with existing final-outcome grades.

This is not a mathematical verifier, a judge, or a per-step Solve evaluation.
"""
from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from eval.chain_eval import load_chain_records, summarize_chain_logs


LIMITATION = (
    "Association with existing final_text correctness only; Verify is not ground truth. "
    "No individual Verify round or mathematical reasoning is graded here."
)


def _rate(count: int, denominator: int) -> dict[str, Any]:
    return {"count": count, "denominator": denominator,
            "rate": count / denominator if denominator else None}


def _group(rows: list[Mapping[str, Any]], split: str, config: str, mode: str | None) -> dict[str, Any]:
    valid = [row for row in rows if not row.get("error")]
    no_verify = [row for row in valid if type(row.get("verify_passed")) is not bool]
    comparable = [row for row in valid if type(row.get("verify_passed")) is bool
                  and type(row.get("correct")) is bool]
    # Mutually exclusive coverage buckets: error, no_verify, unknown grade, comparable.
    unknown = len(valid) - len(no_verify) - len(comparable)
    cells = {
        "accepted_correct": 0, "accepted_wrong": 0,
        "rejected_correct": 0, "rejected_wrong": 0,
    }
    for row in comparable:
        key = ("accepted" if row["verify_passed"] else "rejected")
        key += "_correct" if row["correct"] else "_wrong"
        cells[key] += 1
    accepted = cells["accepted_correct"] + cells["accepted_wrong"]
    rejected = cells["rejected_correct"] + cells["rejected_wrong"]
    if config in ("C3", "C3-mix"):
        scope = "final_tutor_output"
        note = "C3 correctness grades final Tutor output, not Solve; cannot attribute a mismatch to Solve or Verify."
    elif config in ("C2", "C2-mix"):
        scope = "final_solve_output"
        note = "C2 compares the logged final Solve outcome only; no inference about intermediate Solve attempts or Verify rounds."
    else:
        scope = "final_output_without_verify_stage"
        note = "C0/C1 have no Verify stage; any supplied verdict is logged metadata, not proof that Verify ran."
    return {
        "split": split, "config": config, "mode": mode,
        "n_total": len(rows), "n_error": len(rows) - len(valid),
        "n_no_verify": len(no_verify), "n_unknown": unknown,
        "n_comparable": len(comparable), "table_2x2": cells,
        "accepted_but_wrong": _rate(cells["accepted_wrong"], accepted),
        "rejected_but_correct": _rate(cells["rejected_correct"], rejected),
        "correctness_scope": scope, "limitation": f"{LIMITATION} {note}",
    }


def summarize_verify_diagnostics(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Validate via the public chain evaluator, then stratify split/config/mode.

    Rates condition on accepted/rejected *comparable* records respectively.
    Missing verdicts (including C0/C1) are n_no_verify, not rejected. n_unknown
    counts non-error records with a boolean verdict but no boolean final grade.
    Error rows never enter the 2x2, even when a verdict survived in the trace.
    """
    records = list(records)
    summarize_chain_logs(records)  # Public validation, including duplicate identities.
    groups = []
    if records:
        frame = pd.DataFrame([
            {"split": row["split"], "config": row["config"],
             "mode": row.get("tutor_mode", row.get("mode"))}
            for row in records
        ])
        for (split, config, mode), group in frame.groupby(
            ["split", "config", "mode"], dropna=False, sort=False
        ):
            groups.append(_group([records[i] for i in group.index], split, config,
                                 None if pd.isna(mode) else mode))
    groups.sort(key=lambda row: (row["split"], row["config"], row["mode"] is not None,
                                 row["mode"] or ""))
    return {"n_total": len(records), "rows": groups, "limitation": LIMITATION,
            "coverage_definition": "n_total = n_error + n_no_verify + n_unknown + n_comparable",
            "rate_definition": "accepted_but_wrong / accepted comparable; rejected_but_correct / rejected comparable"}


def summarize_verify_jsonl(path: str | Path) -> dict[str, Any]:
    """Read strict chain JSONL (including duplicate/invalid JSON rejection)."""
    return summarize_verify_diagnostics(load_chain_records(path))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, help="Existing graded chain JSONL; never calls a judge")
    args = parser.parse_args(argv)
    print(json.dumps(summarize_verify_jsonl(args.trace), ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
