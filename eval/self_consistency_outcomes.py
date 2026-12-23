"""Offline reconciliation with independently observed *final-answer* correctness.

No judging, response normalization, policy changes, file IO or model clients.
See examples/self_consistency_outcomes_README.md for the explicit input contract.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import isfinite
from numbers import Integral
from typing import Any

import numpy as np
import pandas as pd

from eval.self_consistency_diagnostics import analyze_self_consistency_trace


KEY = ("scope", "id", "split", "k", "min_votes")
LIMITATION = (
    "Offline reconciliation of observed final-answer correctness only; no vote-level "
    "correctness is inferred. Unknown is not incorrect. Synthetic examples are not "
    "validation accuracy. Latency/cost are trace metadata, not network timing/billing. "
    "Caller must use a scope identifying the exact run/data/configuration."
)


def _index(records: Sequence[Mapping[str, Any]], side: str) -> dict:
    indexed = {}
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError(f"{side}: records must be mappings")
        for name in ("scope", "id", "split"):
            value = record.get(name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{side}: {name} must be a nonempty string")
        for name in ("k", "min_votes"):
            value = record.get(name)
            if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or value < 1:
                raise ValueError(f"{side}: {name} must be a positive integer")
        if record["min_votes"] > record["k"]:
            raise ValueError(f"{side}: min_votes must not exceed k")
        key = tuple(record[name] for name in KEY)
        if key in indexed:
            raise ValueError(f"{side}: duplicate key {key!r}")
        indexed[key] = record
    return indexed


def _summary(rows: list[dict]) -> dict:
    true = sum(row["correctness"] is True for row in rows)
    false = sum(row["correctness"] is False for row in rows)
    consensus = [row for row in rows if row["accepted_by_consensus"]]
    consensus_known = sum(row["correctness"] is not None for row in consensus)
    consensus_wrong = sum(row["correctness"] is False for row in consensus)
    out = {
        "n_traces": len(rows), "matched_correctness": sum(row["matched_correctness"] for row in rows),
        "accepted_by_consensus": len(consensus),
        "pro_fallback": sum(row["pro_fallback"] for row in rows),
        "correctness_true": true, "correctness_false": false,
        "correctness_unknown": len(rows) - true - false,
        "accuracy_denominator": true + false,
        "observed_final_accuracy": true / (true + false) if true + false else None,
        "consensus_wrong": consensus_wrong,
        "consensus_correctness_denominator": consensus_known,
        "consensus_wrong_rate": consensus_wrong / consensus_known if consensus_known else None,
    }
    for field in ("latency_s", "cost_usd"):
        known = [row[f"known_{field}"] for row in rows if row[f"known_{field}"] is not None]
        subtotal = sum(known) if known else None
        if subtotal is not None and not isfinite(subtotal):
            raise ValueError(f"{field} aggregate must be finite")
        count_field = "unknown_latency_count" if field == "latency_s" else "unknown_cost_count"
        unknown = sum(row[count_field] for row in rows)
        out[field] = subtotal if not unknown else None
        out[f"known_{field}"] = subtotal
        out[count_field] = unknown
    return out


def analyze_self_consistency_outcomes(
    traces: Sequence[Mapping[str, Any]], correctness: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Validate then left-join traces; report unmatched keys on *both* sides.

    Each trace envelope carries KEY plus ``result``. Each observation carries KEY,
    ``observation='final_answer'``, exact ``final_answer``, ``final_tier`` and
    ``correctness`` (Python bool or None). Missing fields, duplicate keys,
    conflicting (scope,id) metadata, invalid traces and mismatched final answers
    fail closed with ValueError, not a partial accuracy. Different runs must use
    different scope strings. Inputs are never mutated.
    """
    left, right = _index(traces, "traces"), _index(correctness, "correctness")
    scopes = {}
    for key in (*left, *right):
        identity = key[:2]
        if identity in scopes and scopes[identity] != key[2:]:
            raise ValueError(f"conflicting scope for {identity!r}")
        scopes[identity] = key[2:]
    for observation in right.values():
        if observation.get("observation") != "final_answer":
            raise ValueError("correctness must observe final_answer only")
        if "correctness" not in observation or not (
            observation["correctness"] is None or type(observation["correctness"]) is bool
        ):
            raise ValueError("correctness must be bool or None")
        if "final_answer" not in observation or not (
            observation["final_answer"] is None or isinstance(observation["final_answer"], str)
        ):
            raise ValueError("final_answer must be a string or None")
        if observation.get("final_tier") not in ("local", "flash", "pro"):
            raise ValueError("invalid observation final_tier")

    rows = []
    for key, envelope in left.items():
        result = envelope.get("result")
        if not isinstance(result, Mapping):
            raise ValueError("trace result must be a mapping")
        diag = analyze_self_consistency_trace(result, k=envelope["k"], min_votes=envelope["min_votes"])
        observation = right.get(key)
        if observation is not None and (
            observation["final_answer"] != diag["answer"]
            or observation["final_tier"] != diag["final_tier"]
        ):
            raise ValueError(f"final answer/tier conflicts with observation for {key!r}")
        rows.append({
            **dict(zip(KEY, key)), "final_tier": diag["final_tier"], "final_answer": diag["answer"],
            "accepted_by_consensus": diag["acceptance_reason"] == "consensus",
            "pro_fallback": diag["acceptance_reason"] == "pro_fallback",
            "matched_correctness": observation is not None,
            "correctness": observation["correctness"] if observation is not None else None,
            **{field: diag[field] for field in (
                "calls_count", "latency_s", "known_latency_s", "unknown_latency_count",
                "cost_usd", "known_cost_usd", "unknown_cost_count",
            )},
        })
    frame = pd.DataFrame(rows, dtype=object)
    group_fields = ["scope", "split", "k", "min_votes", "final_tier"]
    groups = []
    if rows:
        for group_key, group in frame.groupby(group_fields, sort=True, dropna=False):
            # Convert numpy key integers to builtin values for JSON interoperability.
            group_key = tuple(int(v) if isinstance(v, Integral) else v for v in group_key)
            groups.append({**dict(zip(group_fields, group_key)), **_summary(group.to_dict("records"))})
    return {
        "rows": rows, "summary": _summary(rows), "by_scope_final_tier": groups,
        "unmatched_traces": [dict(zip(KEY, key)) for key in left if key not in right],
        "unmatched_correctness": [dict(zip(KEY, key)) for key in right if key not in left],
        "input_counts": {"traces": len(left), "correctness": len(right)},
        "limitation": LIMITATION,
    }
