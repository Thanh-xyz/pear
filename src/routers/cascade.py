"""R6: Cascade and Hybrid Predictive-Cascade routing policy & offline simulator.

Implements RQ2 comparison (predictive routing vs. cascade):
- Pure cascade: always starts at tier 0 (local), escalates to tier 1 (flash) and
  tier 2 (pro) when the current tier's response fails acceptance/confidence criteria.
- Hybrid cascade (Way C): uses a predictive router's P(local correct) score to skip
  local when P(local) < tau_skip_local (avoiding wasted local latency on hard queries),
  while using cascade escalation for remaining queries.
- Explicitly accumulates cumulative modeled cost and cumulative observed latency
  across every tier actually invoked in the cascade.
"""
from __future__ import annotations

import math
from numbers import Integral, Real
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
from src.answer_extract import extract_choice, extract_final, normalize_expr

TIERS = ("local", "flash", "pro")
_TOL = 1e-12


def _answer(text: Any) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return None
    value = extract_final(text)
    if value is None:
        value = extract_choice(text)
    value = value if value is not None else text
    normalized = normalize_expr(value).strip()
    return normalized or None


def _step(tier: str, response: Any, meta: Mapping[str, Any] | None, **extra: Any) -> dict[str, Any]:
    """Validate metadata; usage-unknown flags override even numeric default costs.

    Flags may be flattened into metadata or retained in its ``extra`` Mapping
    (the LLMResponse contract). Either location can mark spend unknown.
    """
    if meta is None:
        meta = {}
    elif not isinstance(meta, Mapping):
        raise TypeError("metadata must be a Mapping or None")
    nested = meta.get("extra")
    nested = nested if isinstance(nested, Mapping) else {}
    cost_unknown = any(source.get(flag) for source in (meta, nested)
                       for flag in ("usage_missing", "prior_attempt_usage_unknown"))
    return {"tier": tier, "response": response, "latency_s": _finite_nonneg(meta.get("latency_s")),
            "cost_usd": None if cost_unknown else _finite_nonneg(meta.get("cost_usd")), **extra}


def _result(steps: list[dict[str, Any]], answer: str | None, tier: str) -> dict[str, Any]:
    """Aggregate generator metadata, not measured wall-clock/network latency.

    latency_s is the sum in seconds only when every dispatched call supplies a
    finite nonnegative latency and there is at least one call. known_latency_s
    sums only valid observed entries (seconds; null when none are observed).
    unknown_latency_count counts missing/invalid entries out of calls_count,
    including verification calls. A reported zero is a valid observation.
    Empty traces have null totals and zero unknown entries, not measured zero.
    Totals outside the finite float range raise ValueError naming the field.
    """
    costs = [s["cost_usd"] for s in steps]
    latencies = [s["latency_s"] for s in steps if s["latency_s"] is not None]
    unknown_latency_count = len(steps) - len(latencies)
    known_latency = sum(latencies) if latencies else None
    if known_latency is not None and not math.isfinite(known_latency):
        field = "known_latency_s" if unknown_latency_count else "latency_s/known_latency_s"
        raise ValueError(f"{field} total must be finite (telemetry sum overflow)")
    cost = sum(costs) if all(c is not None for c in costs) else None
    if cost is not None and not math.isfinite(cost):
        raise ValueError("cost_usd total must be finite (telemetry sum overflow)")
    return {"answer": answer, "final_tier": tier,
            "latency_s": known_latency if unknown_latency_count == 0 else None,
            "known_latency_s": known_latency, "unknown_latency_count": unknown_latency_count,
            "cost_usd": cost,
            "calls_count": len(steps), "tiers_invoked": [s["tier"] for s in steps], "trace": steps}


def majority_consensus(responses: Sequence[str], min_votes: int = 2) -> str | None:
    """Return the most frequent nonempty answer meeting the vote threshold.

    Ties retain first-seen order, as in the original two-vote helper.
    responses must contain separate responses: scalar text/bytes, Mapping and
    None containers raise TypeError before answer extraction. Empty containers
    return None; individual unextractable responses still do not vote.
    """
    if isinstance(min_votes, (bool, np.bool_)) or not isinstance(min_votes, Integral) or min_votes < 1:
        raise ValueError("min_votes must be a positive integer")
    if responses is None or isinstance(responses, (str, bytes, bytearray, Mapping)):
        raise TypeError("responses must be a container of separate responses, not str, bytes, bytearray, Mapping or None")
    votes = [_answer(r) for r in responses]
    counts: dict[str, int] = {}
    for vote in votes:
        if vote is not None:
            counts[vote] = counts.get(vote, 0) + 1
    return max(counts, key=counts.get) if counts and max(counts.values()) >= min_votes else None


def _validate_prompt(prompt: Any) -> None:
    """Reject invalid input without normalizing the original question."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a nonempty string after stripping whitespace")


def _response_has_error(meta: Mapping[str, Any] | None) -> bool:
    """Read explicit error markers after _step validates the container.

    Supported markers at ``error`` or ``extra.error`` are boolean True,
    nonempty strings, or nonempty Mappings (structured provider errors).
    None, False, empty strings/Mappings and other types are not markers.
    Never infer response failure from absent usage or telemetry. Avoid truth
    testing Mapping objects, which may deliberately disallow it.
    """
    if meta is None:
        return False
    nested = meta.get("extra")
    sources = (meta, nested) if isinstance(nested, Mapping) else (meta,)
    for source in sources:
        marker = source.get("error")
        if (marker is True or isinstance(marker, str) and len(marker) > 0
                or isinstance(marker, Mapping) and len(marker) > 0):
            return True
    return False


def run_self_consistency_cascade(generate_fn, prompt: str, *, k: int = 3, min_votes: int = 2,
                                 temperature: float = 0.7) -> dict[str, Any]:
    """Sample k responses per tier; escalate unless min_votes agree.

    Explicit errors (see _response_has_error) cannot vote or be fallback
    answers. Exhaustion uses the last nonerror Pro response, or None if none
    exists. Error calls retain raw responses and telemetry in the trace, with
    response_error=True; they still consume one of k samples, never lowering
    min_votes. Missing/unextractable answers likewise do not contribute votes.
    generate_fn must be callable (including falsey callables). Invalid generators,
    prompts and parameters are rejected before any generator dispatch.
    Valid prompts are passed through unchanged. Temperature must be a finite
    nonnegative real number (excluding bool); zero is valid and passed unchanged.
    Each response requires Mapping or None metadata; other containers raise
    TypeError before voting or any subsequent dispatch. None means unknown.
    """
    if not callable(generate_fn):
        raise ValueError("generate_fn must be callable")
    _validate_prompt(prompt)
    if isinstance(k, (bool, np.bool_)) or not isinstance(k, Integral) or k < 1:
        raise ValueError("k must be a positive integer")
    if (isinstance(min_votes, (bool, np.bool_)) or not isinstance(min_votes, Integral)
            or not 1 <= min_votes <= k):
        raise ValueError("min_votes must be an integer in [1, k]")
    if isinstance(temperature, (bool, np.bool_)) or not isinstance(temperature, Real):
        raise ValueError("temperature must be a finite real number >= 0")
    try:
        finite_temperature = math.isfinite(temperature)
    except OverflowError:
        finite_temperature = False
    if not finite_temperature or temperature < 0:
        raise ValueError("temperature must be a finite real number >= 0")
    steps = []
    for tier in TIERS:
        responses = []
        fallback = None
        for _ in range(k):
            response, meta = generate_fn(tier=tier, prompt=prompt, temperature=temperature)
            step = _step(tier, response, meta)
            response_error = _response_has_error(meta)
            if response_error:
                step["response_error"] = True
            steps.append(step)
            if not response_error:
                responses.append(response)
                fallback = response
        answer = majority_consensus(responses, min_votes=min_votes)
        if answer is not None:
            return _result(steps, answer, tier)
    return _result(steps, _answer(fallback), "pro")


def parse_verify_verdict(text: str) -> bool | None:
    import re
    match = re.fullmatch(r"\s*(?:\*\*)?(CÓ|KHÔNG)(?:\*\*)?\s*[.!]?\s*", text or "", re.I)
    return None if not match else match.group(1).upper() == "CÓ"


def run_self_verify_cascade(generate_fn, prompt: str) -> dict[str, Any]:
    """Verify each cheap-tier solution against the original question.

    Keep verification dispatches even for empty solutions so their observed
    metadata and verdict remain in the trace; a positive verdict alone cannot
    accept an empty answer. Explicit generation errors cannot supply answers;
    explicit verification errors cannot authorize acceptance (see
    _response_has_error for marker semantics). Verification dispatches are kept
    even after generation errors. Pro remains terminal, but returns answer=None
    on an explicit error. Error calls retain raw responses and telemetry, carry
    response_error=True in the trace, and still count toward cost and latency.
    generate_fn must be callable (including falsey callables). Reject invalid
    generators and prompts before dispatch; preserve valid question text.
    Generation and verification metadata must be Mapping or None; other
    containers raise TypeError before interpreting that response or dispatching
    again. Missing telemetry values remain unknown, not zero.
    """
    if not callable(generate_fn):
        raise ValueError("generate_fn must be callable")
    _validate_prompt(prompt)
    steps = []
    answer = None
    for tier in TIERS:
        response, meta = generate_fn(tier=tier, prompt=prompt)
        step = _step(tier, response, meta)
        response_error = _response_has_error(meta)
        if response_error:
            step["response_error"] = True
        steps.append(step)
        answer = None if response_error else _answer(response)
        if tier == "pro":
            break
        verify_prompt = (
            f'Đề bài gốc:\n{prompt}\n\nLời giải đang xét:\n{response}\n\n'
            'Lời giải trên có đúng với đề bài gốc không? Trả lời CÓ/KHÔNG'
        )
        verify, verify_meta = generate_fn(tier=tier, prompt=verify_prompt)
        verify_step = _step(tier, verify, verify_meta, kind="verify")
        verify_error = _response_has_error(verify_meta)
        if verify_error:
            verify_step["response_error"] = True
        verdict = None if verify_error else parse_verify_verdict(verify)
        steps.append({**verify_step, "verdict": verdict})
        if verdict is True and answer is not None:
            break
    return _result(steps, answer, steps[-1]["tier"])


def _finite_nonneg(value: Any) -> float | None:
    if value is None or isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        return None
    try:
        x = float(value)
    except OverflowError:
        # Unrepresentable per-call observations are unknown, not failed answers.
        # Aggregate overflow of valid observations remains an error in _result.
        return None
    return x if math.isfinite(x) and x >= 0.0 else None


def _has_valid_pred(record: Mapping[str, Any], tier: str) -> bool:
    pred = record.get(f"pred_{tier}")
    if pred is None:
        return False
    if isinstance(pred, float) and math.isnan(pred):
        return False
    return bool(str(pred).strip())


def simulate_cascade_on_logs(
    rows: pd.DataFrame | Sequence[Mapping[str, Any]],
    *,
    p_local: Sequence[float] | None = None,
    p_flash: Sequence[float] | None = None,
    tau_accept_local: float = 0.5,
    tau_accept_flash: float = 0.5,
    tau_skip_local: float = 0.0,
    require_nonempty_pred: bool = True,
) -> dict[str, Any]:
    """Simulate cascade (or hybrid predictive+cascade) on logged 3-tier responses.

    Decision rule per query i:
    1. If p_local is provided and p_local[i] < tau_skip_local:
       Skip local directly (Hybrid Way C), start at flash.
    2. Otherwise invoke local (accruing cost_local + latency_local):
       Accept local iff (not require_nonempty_pred or pred_local nonempty)
       AND (p_local is None or p_local[i] >= tau_accept_local).
    3. If not accepted at local, invoke flash (accruing cost_flash + latency_flash):
       Accept flash iff (not require_nonempty_pred or pred_flash nonempty)
       AND (p_flash is None or p_flash[i] >= tau_accept_flash).
    4. Otherwise invoke pro (accruing cost_pro + latency_pro) and return pro's answer.

    Returns JSON-safe summary with cumulative cost, cumulative latency (mean/p50/p95),
    final tier shares, escalation rates, and accuracy.
    """
    frame = pd.DataFrame(rows)
    n = len(frame)
    if n == 0:
        return {
            "n_rows": 0,
            "accuracy": None,
            "cost_total_usd": None,
            "cost_mean_usd": None,
            "latency_mean_s": None,
            "latency_p50_s": None,
            "latency_p95_s": None,
            "final_tier_shares": {"local": None, "flash": None, "pro": None},
            "tier_invocation_rates": {"local": None, "flash": None, "pro": None},
            "mean_tiers_invoked": None,
        }

    if p_local is not None and len(p_local) != n:
        raise ValueError("p_local length must match rows")
    if p_flash is not None and len(p_flash) != n:
        raise ValueError("p_flash length must match rows")

    correct_count = 0
    total_costs: list[float] = []
    total_lats: list[float] = []
    final_counts = {"local": 0, "flash": 0, "pro": 0}
    invoked_counts = {"local": 0, "flash": 0, "pro": 0}
    tiers_per_query: list[int] = []

    for idx, rec in enumerate(frame.to_dict("records")):
        q_cost = 0.0
        q_lat = 0.0
        q_invoked = 0
        pl = float(p_local[idx]) if p_local is not None else None
        pf = float(p_flash[idx]) if p_flash is not None else None

        chosen_tier: str | None = None

        # Step 1: Decide whether to try local or skip directly to flash (Hybrid Way C)
        skip_local = (pl is not None) and (pl < tau_skip_local - _TOL)
        if not skip_local:
            invoked_counts["local"] += 1
            q_invoked += 1
            c0 = _finite_nonneg(rec.get("cost_usd_local"))
            l0 = _finite_nonneg(rec.get("latency_s_local"))
            if c0 is None or l0 is None:
                raise ValueError(f"Missing cost/latency for local at row {idx}")
            q_cost += c0
            q_lat += l0
            local_ok = (not require_nonempty_pred or _has_valid_pred(rec, "local")) and (
                pl is None or pl >= tau_accept_local - _TOL
            )
            if local_ok:
                chosen_tier = "local"

        # Step 2: Escalate to flash if not yet accepted
        if chosen_tier is None:
            invoked_counts["flash"] += 1
            q_invoked += 1
            c1 = _finite_nonneg(rec.get("cost_usd_flash"))
            l1 = _finite_nonneg(rec.get("latency_s_flash"))
            if c1 is None or l1 is None:
                raise ValueError(f"Missing cost/latency for flash at row {idx}")
            q_cost += c1
            q_lat += l1
            flash_ok = (not require_nonempty_pred or _has_valid_pred(rec, "flash")) and (
                pf is None or pf >= tau_accept_flash - _TOL
            )
            if flash_ok:
                chosen_tier = "flash"

        # Step 3: Escalate to pro
        if chosen_tier is None:
            invoked_counts["pro"] += 1
            q_invoked += 1
            c2 = _finite_nonneg(rec.get("cost_usd_pro"))
            l2 = _finite_nonneg(rec.get("latency_s_pro"))
            if c2 is None or l2 is None:
                raise ValueError(f"Missing cost/latency for pro at row {idx}")
            q_cost += c2
            q_lat += l2
            chosen_tier = "pro"

        final_counts[chosen_tier] += 1
        tiers_per_query.append(q_invoked)
        if bool(rec.get(f"correct_{chosen_tier}")):
            correct_count += 1
        total_costs.append(q_cost)
        total_lats.append(q_lat)

    return {
        "n_rows": int(n),
        "tau_skip_local": float(tau_skip_local),
        "tau_accept_local": float(tau_accept_local),
        "tau_accept_flash": float(tau_accept_flash),
        "correct_count": int(correct_count),
        "accuracy": float(correct_count / n),
        "cost_total_usd": float(sum(total_costs)),
        "cost_mean_usd": float(np.mean(total_costs)),
        "cost_basis": "modeled_non_billed",
        "latency_mean_s": float(np.mean(total_lats)),
        "latency_p50_s": float(np.median(total_lats)),
        "latency_p95_s": float(np.quantile(total_lats, 0.95)),
        "final_tier_counts": final_counts,
        "final_tier_shares": {t: float(final_counts[t] / n) for t in TIERS},
        "tier_invocation_rates": {t: float(invoked_counts[t] / n) for t in TIERS},
        "mean_tiers_invoked": float(np.mean(tiers_per_query)),
    }


def sweep_cascade_thresholds(
    rows: pd.DataFrame | Sequence[Mapping[str, Any]],
    *,
    p_local: Sequence[float],
    p_flash: Sequence[float],
    thresholds: Sequence[float] | None = None,
    tau_skip_local: float = 0.0,
) -> pd.DataFrame:
    """Sweep tau_accept_local across thresholds (with fixed tau_accept_flash=0.5)."""
    grid = list(thresholds) if thresholds is not None else [round(i * 0.05, 2) for i in range(21)]
    out_rows = []
    for tau in grid:
        res = simulate_cascade_on_logs(
            rows,
            p_local=p_local,
            p_flash=p_flash,
            tau_accept_local=tau,
            tau_accept_flash=0.5,
            tau_skip_local=tau_skip_local,
        )
        out_rows.append({
            "threshold": float(tau),
            "tau_skip_local": float(tau_skip_local),
            "n_rows": res["n_rows"],
            "correct_count": res["correct_count"],
            "accuracy": res["accuracy"],
            "cost_total_usd": res["cost_total_usd"],
            "cost_mean_usd": res["cost_mean_usd"],
            "latency_mean_s": res["latency_mean_s"],
            "latency_p50_s": res["latency_p50_s"],
            "latency_p95_s": res["latency_p95_s"],
            "mean_tiers_invoked": res["mean_tiers_invoked"],
            "tier0_share": res["final_tier_shares"]["local"],
            "tier1_share": res["final_tier_shares"]["flash"],
            "tier2_share": res["final_tier_shares"]["pro"],
            "local_invoked_rate": res["tier_invocation_rates"]["local"],
        })
    return pd.DataFrame(out_rows)
