"""Offline, content-free accounting of logged chain calls (never model inference)."""
from __future__ import annotations

import argparse
import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from eval.chain_eval import _validate_record, load_chain_records

METRICS = ("cost_usd", "latency_s", "input_tokens", "output_tokens", "thinking_tokens")
STEPS = {"analyze", "solve", "solve_zero_shot", "solve_cot", "verify", "tutor"}


def _number(value: Any, field: str) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return value >= 0 and math.isfinite(value) and (
            not field.endswith("tokens") or type(value) is int)
    except OverflowError:
        return False


def _metric(calls: list[dict], field: str, complete: bool = True) -> dict:
    values = [call[field] for call in calls if call[field] is not None]
    if field.endswith("tokens"):
        subtotal = sum(values) if values else None
    else:
        try:
            subtotal = math.fsum(values) if values else None
        except OverflowError as exc:
            raise ValueError(f"{field} total must be finite") from exc
        if subtotal is not None and not math.isfinite(subtotal):
            raise ValueError(f"{field} total must be finite")
    return {"known_count": len(values), "call_count": len(calls),
            "coverage": len(values) / len(calls) if calls else None,
            "known_subtotal": subtotal,
            "strict_total": subtotal if calls and len(values) == len(calls) and complete else None}


def _aggregate(calls: list[dict], complete: bool = True) -> dict:
    return {"n_records": len({c["record_index"] for c in calls}),
            "n_trace_calls": len(calls),
            "n_error_calls": sum(c["has_error"] for c in calls),
            "n_retry_calls": sum(c["attempt"] > 1 for c in calls),
            **{field: _metric(calls, field, complete) for field in METRICS}}


def summarize_chain_step_breakdown(
    records: Sequence[Mapping[str, Any]], *, abs_tol: float = 1e-9, rel_tol: float = 1e-6,
) -> dict[str, Any]:
    """Return step/tier, retry, scope and per-record reconciliation tables.

    Each list entry is one call, even when step/attempt repeat. No deduplication,
    filtering of failed calls, imputation, or addition of thinking to output.
    Completeness requires a nonempty trace list and total_calls == its length.
    """
    for tolerance in (abs_tol, rel_tol):
        if not _number(tolerance, "tolerance"):
            raise ValueError("tolerances must be finite nonnegative numbers")
    records = list(records)
    # Reuse validation, not unrelated summary arithmetic (which can overflow
    # before the field-specific trace accounting has a chance to run).
    seen = {}
    for index, record in enumerate(records, 1):
        key = _validate_record(record, f"record {index}")
        if key in seen:
            raise ValueError(f"record {index}: duplicate record; first at record {seen[key]}")
        seen[key] = index
    calls, reconciliation, scopes = [], [], {}
    for index, record in enumerate(records):
        scope = (record["split"], record["config"], record.get("tutor_mode", record.get("mode")))
        traces = record.get("traces")
        if traces is not None and not isinstance(traces, list):
            raise ValueError("traces must be a list or null")
        traces = traces or []
        complete = bool(traces) and record.get("total_calls") == len(traces)
        scopes.setdefault(scope, []).append((index, complete))
        local = []
        for trace in traces:
            if not isinstance(trace, Mapping):
                raise ValueError("trace must be an object")
            if trace.get("step") not in STEPS:
                raise ValueError("unknown trace step")
            if not isinstance(trace.get("tier"), str) or not trace["tier"].strip():
                raise ValueError("trace tier must be a nonempty string")
            if type(trace.get("attempt")) is not int or trace["attempt"] < 1:
                raise ValueError("trace attempt must be a positive integer")
            if trace.get("error") is not None and not isinstance(trace["error"], str):
                raise ValueError("trace error must be string or null")
            call = dict(zip(("split", "config", "mode"), scope))
            call.update(record_index=index, step=trace["step"], tier=trace["tier"],
                        attempt=trace["attempt"], has_error=bool(trace.get("error")))
            for field in METRICS:
                value = trace.get(field)
                if value is not None and not _number(value, field):
                    raise ValueError(f"invalid trace {field}")
                call[field] = value
            local.append(call)
        calls.extend(local)
        totals = _aggregate(local, complete)
        checks = {}
        for field in METRICS:
            actual, expected = totals[field]["strict_total"], record.get(field)
            checkable = actual is not None and expected is not None
            checks[field] = {
                "record_total": expected, "trace_total": actual,
                "delta": actual - expected if checkable else None,
                "status": ("match" if (actual == expected if field.endswith("tokens") else
                                      math.isclose(actual, expected, abs_tol=abs_tol, rel_tol=rel_tol))
                           else "mismatch") if checkable else "not_checkable"}
        reconciliation.append({"record_index": index, **dict(zip(("split", "config", "mode"), scope)),
                               "n_trace_calls": len(local), "record_total_calls": record.get("total_calls"),
                               "traces_complete": complete, "metrics": checks})
    rows, retry_rows, scope_rows = [], [], []
    frame = pd.DataFrame(calls)
    for scope, members in scopes.items():
        indices = {i for i, _ in members}
        local = [c for c in calls if c["record_index"] in indices]
        complete = all(c for _, c in members)
        base = dict(zip(("split", "config", "mode"), scope))
        totals = _aggregate(local, complete)
        scope_rows.append({**base, **totals, "n_records": len(members),
                           "n_records_complete_traces": sum(c for _, c in members)})
        if not local:
            continue
        subframe = frame[frame["record_index"].isin(indices)]
        for (step, tier), group in subframe.groupby(["step", "tier"], sort=True):
            aggregate = _aggregate([calls[int(i)] for i in group.index], complete)
            for field in ("cost_usd", "latency_s"):
                denominator = totals[field]["strict_total"]
                numerator = aggregate[field]["strict_total"]
                aggregate[field]["share_of_scope"] = (
                    numerator / denominator if numerator is not None and denominator else None)
            rows.append({**base, "step": step, "tier": tier, **aggregate})
        for retry in (False, True):
            subset = [c for c in local if (c["attempt"] > 1) == retry]
            if subset:
                retry_rows.append({**base, "is_retry": retry, **_aggregate(subset, complete)})
    return {"n_records": len(records), "n_trace_calls": len(calls), "rows": rows,
            "scope_rows": scope_rows, "retry_rows": retry_rows, "reconciliation": reconciliation,
            "definitions": {
                "latency_s": "Sum of logged trace call latencies, NOT end-to-end wall-clock latency.",
                "retry": "Logged attempt > 1 (Solve/Verify loop); hidden transport retries are not observable.",
                "thinking_tokens": "Separate telemetry; never added to output_tokens.",
                "strict_total": "All call values known and every record has nonempty traces matching total_calls.",
                "coverage": "Known metric values / observed trace calls; separate from trace-list completeness.",
                "tier": "Logged tier verbatim; no inferred Flash/Pro model or pricing.",
                "overhead": "Verify rows include every logged Verify round; shares require a positive complete scope total.",
                "reconciliation": "Missing/partial traces or unknown totals => not_checkable, never mismatch.",
                "token_reconciliation": "Exact integer equality; tolerances apply only to cost_usd/latency_s.",
                "tolerance": {"abs_tol": abs_tol, "rel_tol": rel_tol}}}


def summarize_chain_step_jsonl(path: str | Path, **kwargs: Any) -> dict:
    return summarize_chain_step_breakdown(load_chain_records(path), **kwargs)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(summarize_chain_step_jsonl(args.trace), ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
