"""Offline metrics with explicit missingness and routing-curve conventions."""
from __future__ import annotations

import math
from numbers import Real

import numpy as np
import pandas as pd


def _numbers(values, *, nonnegative=False):
    series = pd.Series(list(values), dtype=object)
    known = series.loc[~series.isna()].tolist()
    if any(isinstance(v, (bool, np.bool_)) or not isinstance(v, Real)
           or not math.isfinite(v) or (nonnegative and v < 0) for v in known):
        raise ValueError("Expected finite numeric observations in the allowed range")
    return np.asarray(known, dtype=float), len(series) - len(known)


def accuracy(correct):
    """Mean of known booleans; missing is excluded, never counted as incorrect."""
    values = pd.Series(list(correct), dtype=object).dropna().tolist()
    if any(not isinstance(v, (bool, np.bool_)) for v in values):
        raise ValueError("Correctness must be boolean or missing")
    return float(np.mean(values)) if values else None


def total_cost(costs):
    """USD total is unknown if any observation is missing or the input is empty."""
    known, missing = _numbers(costs, nonnegative=True)
    return float(known.sum()) if len(known) and not missing else None


def latency_quantile(latencies, q):
    if not isinstance(q, Real) or not math.isfinite(q) or not 0 <= q <= 1:
        raise ValueError("q must lie in [0,1]")
    known, _ = _numbers(latencies, nonnegative=True)
    return float(pd.Series(known).quantile(q, interpolation="linear")) if len(known) else None


def latency_p50(latencies):
    return latency_quantile(latencies, .5)


def latency_p95(latencies):
    return latency_quantile(latencies, .95)


def _probability(value):
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real) or not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Accuracy/call share must lie in [0,1]")
    return float(value)


def pgr(acc_router, acc_weak, acc_strong):
    router, weak, strong = map(_probability, (acc_router, acc_weak, acc_strong))
    if None in (router, weak, strong) or strong <= weak:
        return None
    return (router - weak) / (strong - weak)


def _curve(curve, *, full=False):
    frame = pd.DataFrame(curve).copy()
    needed = {"strong_call_share", "accuracy"}
    if not needed.issubset(frame.columns) or frame.empty:
        raise ValueError("Curve needs strong_call_share and accuracy observations")
    for name in needed:
        frame[name] = [_probability(v) for v in frame[name]]
        if frame[name].isna().any():
            raise ValueError("Curve observations cannot be missing")
    if frame["strong_call_share"].duplicated().any():
        raise ValueError("Duplicate call shares require an explicit tie policy")
    frame = frame.sort_values("strong_call_share")
    if full and (len(frame) < 2 or frame.iloc[0]["strong_call_share"] != 0
                 or frame.iloc[-1]["strong_call_share"] != 1):
        raise ValueError("APGR requires the full [0,1] domain; no extrapolation")
    return frame


def apgr(curve, acc_weak, acc_strong):
    """Trapezoidal normalized area, not the paper's discrete ten-point estimator."""
    frame = _curve(curve, full=True)
    weak, strong = map(_probability, (acc_weak, acc_strong))
    if weak is None or strong is None or strong <= weak:
        return None
    if (not math.isclose(frame.iloc[0]["accuracy"], weak, abs_tol=1e-12)
            or not math.isclose(frame.iloc[-1]["accuracy"], strong, abs_tol=1e-12)):
        raise ValueError("Binary routing endpoints must match weak/strong baseline quality")
    ys = [pgr(v, weak, strong) for v in frame["accuracy"]]
    if any(y is None for y in ys):
        return None
    xs = frame["strong_call_share"].tolist()
    return sum((xs[i+1] - xs[i]) * (ys[i+1] + ys[i]) / 2 for i in range(len(xs)-1))


def cpt(curve, target_pgr, acc_weak, acc_strong):
    """Minimum observed call share meeting a fractional PGR target; no interpolation."""
    target = _probability(target_pgr)
    if target is None:
        raise ValueError("A target PGR is required")
    frame = _curve(curve)
    values = [pgr(v, acc_weak, acc_strong) for v in frame["accuracy"]]
    eligible = [float(x) for x, y in zip(frame["strong_call_share"], values)
                if y is not None and y >= target - 1e-12]
    return min(eligible) if eligible else None


def bootstrap_ci(values, n=1000, seed=42, confidence=.95):
    """Seeded iid mean bootstrap on known observations; not a paired/grouped test."""
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError("n must be a positive resample count")
    if not isinstance(confidence, Real) or not math.isfinite(confidence) or not 0 < confidence < 1:
        raise ValueError("confidence must lie in (0,1)")
    known, missing = _numbers(values)
    result = dict(estimate=None, lower=None, upper=None, n=len(known), n_missing=missing,
                  seed=seed, n_resamples=n, resamples_performed=0, confidence=confidence,
                  method="iid_mean_bootstrap_of_observed_values")
    if not len(known):
        return result
    rng = np.random.default_rng(seed)
    means = [float(rng.choice(known, size=len(known), replace=True).mean()) for _ in range(n)]
    alpha = (1 - confidence) / 2
    lower, upper = pd.Series(means).quantile([alpha, 1-alpha], interpolation="linear")
    result.update(estimate=float(known.mean()), lower=float(lower), upper=float(upper), resamples_performed=n)
    return result


def summarize_observations(frame):
    """Report coverage alongside metrics so missing data never changes the denominator silently."""
    frame = pd.DataFrame(frame)
    for name in ("correct", "cost_usd", "latency_s"):
        if name not in frame:
            raise ValueError(f"Missing observation column: {name}")
    costs, cost_missing = _numbers(frame["cost_usd"], nonnegative=True)
    latencies, latency_missing = _numbers(frame["latency_s"], nonnegative=True)
    return dict(rows=len(frame), correct_observed=int(frame["correct"].notna().sum()),
                accuracy=accuracy(frame["correct"]), cost_observed=len(costs), cost_missing=cost_missing,
                cost_usd=total_cost(frame["cost_usd"]),
                known_cost_subtotal_usd=float(costs.sum()) if len(costs) else None,
                latency_observed=len(latencies), latency_missing=latency_missing,
                latency_p50_s=latency_p50(latencies), latency_p95_s=latency_p95(latencies))
