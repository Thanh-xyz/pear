"""Offline execution adapter for predictive-direct-Pro (week 4, Way C).

This is NOT cascade.py's skip-local-to-Flash simulator. No policy is selected:
the caller supplies a router, threshold, generator and cascade implementation.
"""
from __future__ import annotations

from collections.abc import Mapping
import math
from numbers import Integral, Real
from time import perf_counter
from typing import Any, Callable

from src.routers.base import validate_threshold

TIERS = ("local", "flash", "pro")


def _measurement(value: Any) -> float | None:
    """Missing, malformed or nonfinite telemetry is unknown, never free/zero."""
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        value = float(value)
    except (OverflowError, ValueError):
        return None
    return value if math.isfinite(value) and value >= 0 else None


def _normalize_steps(steps: Any) -> list[dict[str, Any]]:
    if not isinstance(steps, (list, tuple)) or not steps:
        raise ValueError("Callback trace must be a nonempty list/tuple of model steps")
    normalized = []
    for step in steps:
        if not isinstance(step, Mapping) or step.get("tier") not in TIERS:
            raise ValueError("Callback trace must contain valid model tiers")
        normalized.append({**step,
                           "latency_s": _measurement(step.get("latency_s")),
                           "cost_usd": _measurement(step.get("cost_usd"))})
    return normalized


def _total(steps: list[dict[str, Any]], field: str) -> float | None:
    values = [step[field] for step in steps]
    return _measurement(sum(values)) if all(value is not None for value in values) else None


def run_hybrid_cascade(
    router: Any,
    prompt: str,
    *,
    threshold: float,
    generate_fn: Callable,
    cascade_fn: Callable,
    clock: Callable[[], float] = perf_counter,
) -> dict[str, Any]:
    """Route one question, dispatch Pro once or delegate once to a cascade.

    Public callback contract:
    * router.route([prompt], threshold=threshold) -> one integer tier 0/1/2.
      Only predicted tier 2 bypasses cascade; 0 AND 1 delegate to cascade.
    * generate_fn(tier="pro", prompt=prompt) -> (answer: str|None, meta).
      meta is a mapping or None; missing cost_usd/latency_s stays None.
      A direct-Pro meta.error other than None (even an empty/false marker)
      suppresses the public answer, without retry or cascade fallback. The
      original response/error and the one Pro call remain in the trace, and
      observed cost/latency still count. Missing error or error=None succeeds.
    * cascade_fn(generate_fn, prompt) -> mapping with answer: str|None,
      final_tier: local/flash/pro, trace: nonempty sequence of step mappings.
      Each trace entry represents ONE model call, including verification calls,
      with tier, optional latency_s/cost_usd and arbitrary additional metadata.
      Compatible with run_self_consistency_cascade/run_self_verify_cascade.

    Trace entries, not callback aggregate totals, are the telemetry authority.
    Usage remains per-step (no inferred token sums or reasoning double count).
    Model latency is summed once; latency_s adds ONLY separately measured router
    overhead. It is not wall-clock latency of Python/callback processing.
    A sum that overflows finite telemetry is unknown (None), never zero/infinity.
    Invalid input/router decisions fail before model dispatch. Callback/router
    exceptions propagate unchanged: no retry, fallback, incorrectness label or
    fabricated error telemetry. A failing callback may already have sent calls;
    its partial telemetry is the caller's responsibility. Injected callbacks
    themselves are responsible for backend safety and truthful model traces.
    """
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a nonempty string")
    threshold = validate_threshold(threshold)
    if (not callable(getattr(router, "route", None))
            or not all(callable(fn) for fn in (generate_fn, cascade_fn, clock))):
        raise TypeError("router.route and callbacks must be callable")
    start = _measurement(clock())
    if start is None:
        raise ValueError("clock must return a finite nonnegative number")
    decisions = router.route([prompt], threshold=threshold)
    end = _measurement(clock())
    if end is None or end < start:
        raise ValueError("clock must be monotonic and finite")
    if isinstance(decisions, (str, bytes, Mapping)):
        raise ValueError("router must return one integer tier")
    try:
        decisions = list(decisions)
    except TypeError as exc:
        raise ValueError("router must return one integer tier") from exc
    if (len(decisions) != 1 or isinstance(decisions[0], bool)
            or not isinstance(decisions[0], Integral) or decisions[0] not in (0, 1, 2)):
        raise ValueError("router must return one integer tier in 0,1,2")
    decision = int(decisions[0])
    branch = "direct_pro" if decision == 2 else "cascade"
    if decision == 2:
        answer, meta = generate_fn(tier="pro", prompt=prompt)
        if meta is not None and not isinstance(meta, Mapping):
            raise ValueError("generator metadata must be a mapping or None")
        steps = _normalize_steps([{**({} if meta is None else meta),
                                   "tier": "pro", "response": answer}])
        final_tier = "pro"
    else:
        result = cascade_fn(generate_fn, prompt)
        if not isinstance(result, Mapping):
            raise ValueError("cascade callback must return a mapping")
        steps = _normalize_steps(result.get("trace"))
        final_tier = result.get("final_tier")
        if final_tier not in TIERS or final_tier != steps[-1]["tier"]:
            raise ValueError("cascade final_tier must match last trace tier")
        answer = result.get("answer")
    if answer is not None and not isinstance(answer, str):
        raise ValueError("callback answer must be a string or None")
    if decision == 2 and steps[0].get("error") is not None:
        answer = None
    overhead = end - start
    model_latency = _total(steps, "latency_s")
    return {
        "answer": answer, "final_tier": final_tier,
        "predictive_tier": decision, "execution_branch": branch,
        "router_latency_s": overhead, "model_latency_s": model_latency,
        "latency_s": None if model_latency is None else _measurement(overhead + model_latency),
        "cost_usd": _total(steps, "cost_usd"), "calls_count": len(steps),
        "tiers_invoked": [step["tier"] for step in steps],
        "trace": {"predictive": {"tier": decision, "latency_s": overhead},
                  "execution_branch": branch, "model_steps": steps},
    }
