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
from numbers import Real
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

TIERS = ("local", "flash", "pro")
_TOL = 1e-12


def _finite_nonneg(value: Any) -> float | None:
    if value is None or isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        return None
    x = float(value)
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
