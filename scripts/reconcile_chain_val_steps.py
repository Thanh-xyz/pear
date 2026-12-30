"""Reconcile AP10102 val checkpoints with observed per-step call telemetry offline."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.chain_step_breakdown import summarize_chain_step_breakdown
from scripts import plan_chain_val_calls
from scripts import summarize_chain_val_panel as panel


def reconcile(checkpoints, *, simulated: bool, directory=plan_chain_val_calls.PACKET,
              max_verify_retries: int = 2):
    """Validate checkpoint scope with AP10102, then account only logged traces."""
    info, labels, groups, fingerprints, modes, sources, bound = panel.load_checkpoints(
        checkpoints, simulated=simulated, directory=directory)
    expected_ids = set(labels)
    configs = []
    for config in panel.CONFIGS:
        records_by_id = groups[config]
        records = list(records_by_id.values())
        breakdown = summarize_chain_step_breakdown(records)
        missing_ids = sorted(expected_ids - records_by_id.keys())
        missing_trace_ids = sorted(
            qid for qid, row in records_by_id.items()
            if not isinstance(row.get("traces"), list) or not row["traces"]
        )
        total_calls_mismatch_ids = sorted(
            qid for qid, row in records_by_id.items()
            if isinstance(row.get("traces"), list)
            and row.get("total_calls") != len(row["traces"])
        )
        cost_mismatch_ids = sorted(
            records[check["record_index"]]["id"]
            for check in breakdown["reconciliation"]
            if check["metrics"]["cost_usd"]["status"] == "mismatch"
        )
        configs.append({
            "config": config,
            "manifest_sha256": fingerprints.get(config),
            "tutor_mode": modes.get(config),
            "scope_binding": ("no_records" if not records else
                              "sidecar" if fingerprints.get(config) in bound else "fingerprint_only"),
            "coverage": {
                "expected_ids": len(expected_ids),
                "observed_ids": len(records_by_id),
                "missing_ids": missing_ids,
                "observed_trace_calls": breakdown["n_trace_calls"],
                "records_with_missing_or_empty_trace": len(missing_trace_ids),
                "missing_or_empty_trace_ids": missing_trace_ids,
                "total_calls_mismatch_records": len(total_calls_mismatch_ids),
                "total_calls_mismatch_ids": total_calls_mismatch_ids,
                "total_cost_mismatch_records": len(cost_mismatch_ids),
                "total_cost_mismatch_ids": cost_mismatch_ids,
            },
            "step_by_tier": breakdown["rows"],
            "retry": breakdown["retry_rows"],
            "scope_totals": breakdown["scope_rows"],
            "reconciliation": breakdown["reconciliation"],
        })
    budget = plan_chain_val_calls.plan(max_verify_retries, directory=directory)
    return {
        "schema_version": 1,
        "task_id": "AP10301b",
        "simulated": simulated,
        "panel": info,
        "checkpoints": sources,
        "observed": {
            "source": "checkpoint traces; each trace entry is one observed call",
            "configs": configs,
        },
        "predicted": {
            "source": "AP9991 logical call budget; kept separate from observations",
            "max_verify_retries": budget["max_verify_retries"],
            "transport_retries_included": budget["transport_retries_included"],
            "transport_attempts": budget["transport_attempts"],
            "scenarios": budget["scenarios"],
        },
        "definitions": {
            "trace_missing": "A checkpoint record has no nonempty trace list; metrics cannot be fully reconciled.",
            "total_calls_mismatch": "Observed trace list length differs from checkpoint total_calls.",
            "total_cost_mismatch": "A checkable per-record cost_usd total differs from summed trace costs; unknown totals remain not_checkable.",
            "thinking_tokens": "Reported separately and never added to output_tokens.",
            "retry": "Logged trace attempt > 1; hidden transport retries are not observable.",
            "prices": "No tier pricing is inferred; this artifact reports recorded cost only.",
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panel", type=Path, default=plan_chain_val_calls.PACKET)
    parser.add_argument("--checkpoint", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True, help="New JSON file only")
    parser.add_argument("--max-verify-retries", type=int, default=2)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument("--simulated", action="store_true")
    kind.add_argument("--real", action="store_true")
    args = parser.parse_args(argv)
    for path in args.checkpoint:
        if args.output.resolve() in (path.resolve(), Path(str(path) + ".manifest.json").resolve()):
            parser.error("Output cannot be a checkpoint or sidecar")
    result = reconcile(args.checkpoint, simulated=args.simulated, directory=args.panel,
                       max_verify_retries=args.max_verify_retries)
    raw = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(raw)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
