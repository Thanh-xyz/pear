"""Replay selected-tier logs without fitting or model/provider inference.

The caller supplies a previously validated reviewed join with normalized
end-to-end latency, including limiter/counting/retries. This module validates the
row schema and preserves its complete single-split scope; it does not attest
source hashes or infer latency semantics from raw legacy logs. If an optional
latency_scope_<tier> is supplied, mismatching latency becomes unknown. Adding
separately measured router overhead does not establish deployment latency.
"""
from __future__ import annotations

from hashlib import sha256
import json
import math
from numbers import Integral, Real
from time import perf_counter

import numpy as np
import pandas as pd

from src.labeling import LATENCY_SCOPE, TIERS
from src.metrics import summarize_observations
from src.routers.base import validate_threshold


def _missing(value):
    return value is None or value is pd.NA or (isinstance(value, Real) and math.isnan(value))


def _correct(value):
    if _missing(value):
        return None
    if not isinstance(value, (bool, np.bool_)):
        raise ValueError("Reviewed correctness must be boolean or missing")
    return bool(value)


def _number(value):
    if _missing(value):
        return None
    if (isinstance(value, (bool, np.bool_)) or not isinstance(value, Real)
            or not math.isfinite(value) or value < 0):
        raise ValueError("Logged cost and latency must be finite, nonnegative or missing")
    return float(value)


def _rows(rows):
    frame = pd.DataFrame(rows).copy(deep=True)
    required = {"id", "source", "split", "question"} | {
        f"{field}_{tier}" for tier in TIERS for field in ("correct", "cost_usd", "latency_s")}
    if frame.empty or not required.issubset(frame):
        raise ValueError("Simulator requires nonempty reviewed wide-join rows")
    for field in ("id", "source", "question"):
        if not frame[field].map(lambda value: isinstance(value, str) and bool(value.strip())).all():
            raise ValueError("Row identity, source and question must be nonempty strings")
    if (frame.id.duplicated().any() or frame.split.nunique(dropna=False) != 1
            or not frame.split.isin(["train", "val", "test"]).all()):
        raise ValueError("Unique IDs from exactly one declared split are required")
    for tier in TIERS:
        frame["correct_" + tier] = pd.array([_correct(value) for value in frame["correct_" + tier]], dtype="boolean")
        for field in ("cost_usd", "latency_s"):
            frame[field + "_" + tier] = [_number(value) for value in frame[field + "_" + tier]]
        scope_field = "latency_scope_" + tier
        if scope_field in frame:
            frame.loc[~frame[scope_field].eq(LATENCY_SCOPE), "latency_s_" + tier] = None
    return frame.reset_index(drop=True)


def _latency_stats(values, prefix):
    values = pd.Series(list(values), dtype="float64")
    known = values.dropna()
    complete = len(known) == len(values) and bool(len(values))
    observed = {"mean": float(known.mean()) if len(known) else None,
                "p50": float(known.quantile(.5)) if len(known) else None,
                "p95": float(known.quantile(.95)) if len(known) else None}
    return {prefix + "_observed": len(known), prefix + "_missing": len(values) - len(known),
            **{prefix + "_" + name + "_s": value if complete else None for name, value in observed.items()},
            **{prefix + "_" + name + "_observed_s": value for name, value in observed.items()}}


def _dispatch(router, question, threshold, measure_overhead):
    started = perf_counter() if measure_overhead else None
    route = router.route([question], threshold)
    if isinstance(route, (str, bytes)):
        raise ValueError("Router must return one integer tier per question")
    route = list(route)
    if (len(route) != 1 or isinstance(route[0], (bool, np.bool_))
            or not isinstance(route[0], Integral) or route[0] not in (0, 1, 2)):
        raise ValueError("Router must return one integer tier per question")
    # Iteration can perform lazy prediction, so consume and validate dispatch
    # before stopping the per-request clock.
    elapsed = perf_counter() - started if measure_overhead else None
    if elapsed is not None and (not math.isfinite(elapsed) or elapsed < 0):
        raise ValueError("Invalid measured router time")
    return int(route[0]), elapsed


def simulate_router(router, rows, thresholds, *, measure_overhead=True):
    """Return (summary, per-ID details) for every threshold, preserving row order.

    Predict+dispatch is measured separately for each question, including cold
    calls; batch means are never used as per-request p50/p95. With measurement
    disabled, overhead and latency-plus-overhead remain unknown, not zero.
    """
    if type(measure_overhead) is not bool:
        raise ValueError("measure_overhead must be boolean")
    if isinstance(thresholds, (str, bytes)):
        raise ValueError("Threshold grid must contain unique finite values")
    grid = [validate_threshold(value) for value in thresholds]
    if not grid or len(set(grid)) != len(grid):
        raise ValueError("Threshold grid must contain unique finite values")
    frame = _rows(rows)
    records = frame.to_dict("records")
    scope_hash = sha256(json.dumps(frame.id.tolist(), ensure_ascii=False,
                                   separators=(",", ":")).encode()).hexdigest()
    summaries, all_details = [], []
    for threshold in grid:
        details = []
        for row in records:
            index, overhead = _dispatch(router, row["question"], threshold, measure_overhead)
            tier = TIERS[index]
            model_latency = _number(row["latency_s_" + tier])
            detail = dict(threshold=threshold, id=row["id"], source=row["source"], split=row["split"],
                          question_sha256=sha256(row["question"].encode()).hexdigest(),
                          tier_index=index, tier=tier, correct=_correct(row["correct_" + tier]),
                          cost_usd=_number(row["cost_usd_" + tier]), model_latency_s=model_latency,
                          router_overhead_s=overhead,
                          replay_plus_router_latency_s=(None if model_latency is None or overhead is None
                                                        else model_latency + overhead))
            details.append(detail)
        selected = pd.DataFrame(details)
        metric = summarize_observations(selected[["correct", "cost_usd", "model_latency_s"]].rename(
            columns={"model_latency_s": "latency_s"}))
        correct_complete = metric["correct_observed"] == len(frame)
        summary = dict(threshold=threshold, router=type(router).__name__, split=frame.split.iloc[0],
                       scope_rows=len(frame), ordered_scope_ids_sha256=scope_hash,
                       status="READY_SELECTED_CORRECTNESS" if correct_complete else "INCOMPLETE_SELECTED_CORRECTNESS",
                       accuracy=metric["accuracy"] if correct_complete else None,
                       accuracy_observed=metric["accuracy"], correct_observed=metric["correct_observed"],
                       correct_missing=len(frame) - metric["correct_observed"],
                       cost_usd=metric["cost_usd"], cost_observed=metric["cost_observed"],
                       cost_missing=metric["cost_missing"], known_cost_subtotal_usd=metric["known_cost_subtotal_usd"],
                       billed_cost_usd=None,
                       cost_basis="logged_model_cost_not_provider_bill",
                       model_latency_scope=LATENCY_SCOPE,
                       router_overhead_scope="per_question_route_including_prediction_and_dispatch_cold_calls_included",
                       latency_interpretation="saved_collection_model_latency_plus_separately_measured_router_not_deployment_latency")
        summary.update(_latency_stats(selected.model_latency_s, "model_latency"))
        summary.update(_latency_stats(selected.router_overhead_s, "router_overhead"))
        summary.update(_latency_stats(selected.replay_plus_router_latency_s, "replay_plus_router"))
        for index, tier in enumerate(TIERS):
            count = int(selected.tier.eq(tier).sum())
            summary[f"tier{index}_calls"] = count
            summary[f"tier{index}_share"] = count / len(frame)
        summary["metrics_complete"] = (correct_complete and metric["cost_missing"] == 0
            and summary["model_latency_missing"] == 0 and summary["router_overhead_missing"] == 0)
        summaries.append(summary)
        all_details.extend(details)
    return pd.DataFrame(summaries), pd.DataFrame(all_details)
