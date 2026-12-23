"""Offline diagnostics for run_self_consistency_cascade outputs, never a judge."""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from math import isfinite
from numbers import Integral
from typing import Any

import numpy as np
import pandas as pd

from src.routers.cascade import TIERS, _answer, _finite_nonneg, majority_consensus


LIMITATION = (
    "Offline trace diagnostics only: consensus is not mathematical correctness or accuracy. "
    "Latency/cost are generator metadata, not measured network latency or verified billing."
)


def _telemetry(steps: list[Mapping[str, Any]]) -> dict[str, Any]:
    out = {}
    for key, known_key, unknown_key in (
        ("latency_s", "known_latency_s", "unknown_latency_count"),
        ("cost_usd", "known_cost_usd", "unknown_cost_count"),
    ):
        values = [_finite_nonneg(step.get(key)) for step in steps]
        known = [value for value in values if value is not None]
        unknown = len(values) - len(known)
        total = sum(known) if known else None
        # Fail closed even for partial metadata: known subtotals are output too.
        if total is not None and not isfinite(total):
            raise ValueError(f"{key} aggregate must be finite")
        out[key] = total if not unknown else None
        out[known_key] = total
        out[unknown_key] = unknown
    return out


def analyze_self_consistency_trace(
    result: Mapping[str, Any], *, k: int = 3, min_votes: int = 2,
) -> dict[str, Any]:
    """Analyze an unmodified cascade result using the cascade's answer helpers.

    k/min_votes must match the generating run (the current result does not store
    them). Reject incomplete/inconsistent paths rather than invent acceptance.
    Only invoked tiers have rows. Cumulative telemetry includes all earlier calls.
    Optional response_error must be a Python bool: True excludes a response from
    votes and Pro fallback, False/absent preserves legacy eligibility. Error calls
    still consume a sample and contribute telemetry; min_votes never changes.
    Non-finite telemetry aggregates raise ValueError naming the source field,
    including known subtotals when some calls have missing metadata.
    result must be a Mapping; calls_count must be a positive non-bool Integral.
    Path metadata uses Python strings and a list of Python strings, validated
    before comparison (no array truthiness or numeric coercion).
    Final answer must be an exact Python str or None, validated before votes
    and telemetry; do not coerce or normalize the reported answer.
    """
    if not isinstance(result, Mapping):
        raise ValueError("result must be a Mapping")
    answer = result.get("answer")
    if answer is not None and type(answer) is not str:
        raise ValueError("answer must be a Python str or None")
    for name, value in (("k", k), ("min_votes", min_votes)):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) or value < 1:
            raise ValueError(f"{name} must be a positive integer")
    if min_votes > k:
        raise ValueError("min_votes must not exceed k")
    trace = result.get("trace")
    if not isinstance(trace, list) or not trace or len(trace) % k or len(trace) > k * len(TIERS):
        raise ValueError("trace must contain complete, nonempty tier batches")
    expected_tiers = [tier for tier in TIERS[:len(trace) // k] for _ in range(k)]
    if any(not isinstance(step, Mapping) or type(step.get("tier")) is not str
           or step.get("tier") != tier or "kind" in step
           for step, tier in zip(trace, expected_tiers)):
        raise ValueError("trace must follow the self-consistency tier path")
    if any("response_error" in step and type(step["response_error"]) is not bool for step in trace):
        raise ValueError("response_error must be a Python bool when present")
    final_tier = expected_tiers[-1]
    calls_count = result.get("calls_count")
    if (isinstance(calls_count, (bool, np.bool_))
            or not isinstance(calls_count, Integral) or calls_count < 1):
        raise ValueError("calls_count must be a positive integer")
    reported_final_tier = result.get("final_tier")
    if type(reported_final_tier) is not str:
        raise ValueError("final_tier must be a Python string")
    tiers_invoked = result.get("tiers_invoked")
    if not isinstance(tiers_invoked, list) or any(type(tier) is not str for tier in tiers_invoked):
        raise ValueError("tiers_invoked must be a list of Python strings")
    if (reported_final_tier != final_tier or calls_count != len(trace)
            or len(tiers_invoked) != len(expected_tiers)
            or any(tier != expected for tier, expected in zip(tiers_invoked, expected_tiers))):
        raise ValueError("result counters/path do not match trace")

    rows = []
    for start in range(0, len(trace), k):
        steps = trace[start:start + k]
        responses = [step.get("response") for step in steps if not step.get("response_error", False)]
        # Deliberately share normalization and first-seen tie handling with cascade.
        votes = Counter(vote for response in responses if (vote := _answer(response)) is not None)
        consensus = majority_consensus(responses, min_votes=min_votes)
        terminal = start + k == len(trace)
        if not terminal and consensus is not None:
            raise ValueError("trace continues after a consensus acceptance")
        if terminal and consensus is None and final_tier != "pro":
            raise ValueError("trace stops before acceptance or Pro fallback")
        row = {
            "tier": steps[0]["tier"], "calls_count": len(steps),
            "nonempty_votes": sum(votes.values()), "vote_groups": dict(votes),
            "max_votes": max(votes.values(), default=0), "min_votes_met": consensus is not None,
            "consensus_answer": consensus, "final_tier": final_tier,
            "is_final_tier": terminal, "accepted_by_consensus": terminal and consensus is not None,
            "pro_fallback": terminal and consensus is None,
            "cumulative_calls_count": start + k, **_telemetry(steps),
        }
        row.update({f"cumulative_{key}": value for key, value in _telemetry(trace[:start + k]).items()})
        rows.append(row)

    last = rows[-1]
    # Producer fallback is the last nonerror Pro response, even if empty; never
    # borrow an earlier tier's response or skip an empty successful response.
    fallback = next((step.get("response") for step in reversed(trace[-k:])
                     if not step.get("response_error", False)), None)
    expected_answer = last["consensus_answer"] if last["min_votes_met"] else _answer(fallback)
    if answer != expected_answer:
        raise ValueError("final answer does not match consensus/fallback")
    return {
        "k": int(k), "min_votes": int(min_votes), "rows": rows,
        "calls_count": len(trace), "final_tier": final_tier, "answer": answer,
        "acceptance_reason": "consensus" if last["min_votes_met"] else "pro_fallback",
        **_telemetry(trace), "limitation": LIMITATION,
    }


def self_consistency_tier_table(result: Mapping[str, Any], **kwargs: Any) -> pd.DataFrame:
    """Pandas presentation; retain nullable totals as objects (None, not zero/NaN)."""
    return pd.DataFrame(analyze_self_consistency_trace(result, **kwargs)["rows"], dtype=object)
