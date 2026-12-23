"""Offline structural retry diagnostics; Verify is never mathematical ground truth."""
from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from eval.chain_eval import load_chain_records, summarize_chain_logs

TERMINALS = ("missing_trace", "inconsistent_trace", "step_error", "record_error",
             "no_verify", "unknown_verdict", "pass_first", "reject_then_pass",
             "rejected_at_end")
LIMITATION = (
    "Structural observations only: Verify is not ground truth; reject_then_pass is not "
    "mathematical rescue. No intermediate solution is graded from final correctness. "
    "rejected_at_end means all observed rounds rejected, not proven budget exhaustion: "
    "the public record does not specify the configured retry budget."
)


def _diagnose(record: Mapping[str, Any]) -> dict:
    base = {"id": record["id"], "split": record["split"], "config": record["config"],
            "mode": record.get("tutor_mode", record.get("mode"))}
    traces = record.get("traces")
    findings = []
    if traces is not None and not isinstance(traces, list):
        findings.append("invalid_trace_container")
    missing = not isinstance(traces, list) or not traces
    traces = traces if isinstance(traces, list) else []
    if missing:
        findings.append("missing_trace")
    total = record.get("total_calls")
    calls_match = total == len(traces) if total is not None else None
    if total is None:
        findings.append("total_calls_unknown")
    elif not calls_match:
        findings.append("total_calls_mismatch")

    direct = record["config"] in ("C0", "C1")
    tutor = record["config"].startswith("C3")
    expected = ("solve_zero_shot" if record["config"] == "C0" else "solve_cot") if direct else "analyze"
    attempt = 1
    verdicts, attempts, errors = [], [], []
    policy_positions = []
    n_solve = n_verify = 0
    for position, trace in enumerate(traces):
        if not isinstance(trace, Mapping):
            findings.append(f"invalid_trace:{position}")
            continue
        step, logged_attempt = trace.get("step"), trace.get("attempt")
        n_solve += step in ("solve", "solve_zero_shot", "solve_cot")
        n_verify += step == "verify"
        if step != expected or expected is None:
            findings.append(f"step_order:{position}")
        wanted_attempt = attempt if step in ("solve", "verify") else 1
        if type(logged_attempt) is not int or logged_attempt != wanted_attempt:
            findings.append(f"attempt_inconsistent:{position}")
        error = trace.get("error")
        if error is not None and (not isinstance(error, str) or not error.strip()):
            findings.append(f"invalid_step_error:{position}")
        parsed = trace.get("parsed_json")
        value = parsed.get("hop_le") if isinstance(parsed, Mapping) else None
        # C3 annotates the final Verify with policy markers, not transport failures.
        policy_marker = tutor and step == "verify" and (
            (error == "verify_failed" and value is False) or
            (error == "verify_unknown" and type(value) is not bool))
        if policy_marker:
            policy_positions.append(position)
        failed = error is not None and not policy_marker
        if failed:
            errors.append({"position": position, "step": step})
        if step == "verify":
            verdict = ("pass" if value else "reject") if type(value) is bool and not failed else "unknown"
            verdicts.append(verdict)
            attempts.append(logged_attempt if type(logged_attempt) is int else None)
        if failed:
            expected = None
        elif step == "analyze":
            expected = "solve"
        elif step == "solve":
            expected = "verify"
        elif step == "verify":
            if verdicts[-1] == "reject":
                attempt += 1
                expected = "solve"
            else:
                expected = "tutor" if tutor and verdicts[-1] == "pass" else None
        else:
            expected = None
    structural = any(f.startswith(("invalid_", "step_order:", "attempt_inconsistent:")) for f in findings)
    if not missing and not errors:
        if expected == "verify" or (not direct and not verdicts):
            findings.append("incomplete_sequence")
            structural = True
        if expected == "tutor":
            findings.append("missing_tutor")
            structural = True
    loops = record.get("verify_loops")
    if loops is not None and loops != n_verify:
        findings.append("verify_loops_mismatch")
    # The runner's generic step_error summarizes *any* trace.error, including
    # C3's terminal policy annotation. Ignore only that exact aggregate when
    # the sole annotated call is the final, consistent policy marker. Explicit
    # record/grader errors and genuine trace failures retain their precedence.
    aggregate_policy_error = (
        record.get("error") == "step_error"
        and policy_positions == [len(traces) - 1]
        and not errors
    )
    if missing:
        terminal = "missing_trace"
    elif structural:
        terminal = "inconsistent_trace"
    elif errors:
        terminal = "step_error"
    elif record.get("error") and not aggregate_policy_error:
        terminal = "record_error"
    elif direct:
        terminal = "no_verify"
    elif not verdicts or verdicts[-1] == "unknown":
        terminal = "unknown_verdict"
    elif verdicts[-1] == "reject":
        terminal = "rejected_at_end"
    else:
        terminal = "pass_first" if len(verdicts) == 1 else "reject_then_pass"
    return {**base, "n_trace_calls": len(traces), "n_solve": n_solve, "n_verify": n_verify,
            "verdict_sequence": verdicts, "verify_attempts": attempts, "terminal": terminal,
            "step_errors": errors, "findings": findings, "trace_missing": missing,
            "total_calls_match": calls_match,
            "trace_coverage_complete": not missing and calls_match is True,
            "retry_budget_exhausted": None}


def summarize_chain_retry_trajectories(records: Sequence[Mapping[str, Any]]) -> dict:
    """Validate public records globally, preserve trace order, return pandas-ready tables.

    Duplicate identities fail even across input permutations. Coverage findings can
    overlap; terminal groups cannot. Error strings and all generated text are omitted.
    """
    records = list(records)
    summarize_chain_logs(records)
    trajectories = [_diagnose(record) for record in records]
    trajectories.sort(key=lambda r: (r["split"], r["config"], r["mode"] or "", r["id"]))
    rows = []
    frame = pd.DataFrame(trajectories)
    if not frame.empty:
        for (split, config, mode), group in frame.groupby(["split", "config", "mode"], dropna=False, sort=True):
            rows.append({"split": split, "config": config, "mode": None if pd.isna(mode) else mode,
                         "n_total": len(group),
                         "terminal_counts": {t: int((group.terminal == t).sum()) for t in TERMINALS},
                         "n_missing_trace": int(group.trace_missing.sum()),
                         "n_complete_trace_coverage": int(group.trace_coverage_complete.sum()),
                         "n_total_calls_mismatch": sum(r is False for r in group.total_calls_match),
                         "n_total_calls_unknown": sum(r is None for r in group.total_calls_match),
                         "n_records_with_findings": sum(bool(f) for f in group.findings),
                         "n_findings": sum(map(len, group.findings))})
    return {"n_total": len(records), "rows": rows, "trajectories": trajectories,
            "terminal_counts": {t: sum(r["terminal"] == t for r in trajectories) for t in TERMINALS},
            "limitation": LIMITATION}


def summarize_chain_retry_jsonl(path: str | Path) -> dict:
    return summarize_chain_retry_trajectories(load_chain_records(path))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(summarize_chain_retry_jsonl(args.trace), ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
