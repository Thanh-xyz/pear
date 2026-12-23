"""Pure offline, record-level reconciliation; no runner, client or bootstrap.

Canonical records and explicit latency semantics are documented in
examples/simulation_reconciliation_README.md. All deltas are execution minus
simulation. Missing values are never imputed.
"""
from collections.abc import Mapping
import math
from numbers import Real

import numpy as np
import pandas as pd


def _missing(value):
    return value is None or value is pd.NA or (
        isinstance(value, Real) and not isinstance(value, (bool, np.bool_))
        and math.isnan(value)
    )


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value


def _number(value, field):
    if _missing(value):
        return None
    if (isinstance(value, (bool, np.bool_)) or not isinstance(value, Real)
            or not math.isfinite(value) or value < 0):
        raise ValueError(f"{field} must be finite nonnegative numeric or missing")
    return float(value)


def _index(records):
    if isinstance(records, pd.DataFrame):
        records = records.to_dict("records")
    result = {}
    for row in records:
        if not isinstance(row, Mapping):
            raise ValueError("each record must be a mapping")
        item = {k: _text(row.get(k), k) for k in
                ("id", "config_name", "group", "split", "mode")}
        key = (item["config_name"], item["id"])
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        correct = row.get("correct")
        if not _missing(correct) and not isinstance(correct, (bool, np.bool_)):
            raise ValueError("correct must be boolean or missing")
        error, answer = row.get("error"), row.get("answer_text")
        if not _missing(error) and not isinstance(error, str):
            raise ValueError("error must be string or missing")
        if not _missing(answer) and not isinstance(answer, str):
            raise ValueError("answer_text must be string or missing")
        failed = (not _missing(error) and bool(error)) or (
            "answer_text" in row and (_missing(answer) or not answer.strip()))
        item["correct"] = None if _missing(correct) or failed else bool(correct)
        item["cost_usd"] = _number(row.get("cost_usd"), "cost_usd")
        tier = row.get("tier")
        item["tier"] = None if _missing(tier) else _text(tier, "tier")
        item["latency_value"] = _number(row.get("latency_value"), "latency_value")
        # Partial metadata is rejected rather than silently assigning semantics.
        fields = ("latency_kind", "latency_scope", "latency_unit")
        metadata = [row.get(k) for k in fields]
        if item["latency_value"] is not None or any(not _missing(v) for v in metadata):
            item.update({k: _text(row.get(k), k) for k in fields})
            if item["latency_kind"] not in ("modeled", "observed_wall_clock"):
                raise ValueError("invalid latency_kind")
            if item["latency_unit"] not in ("s", "ms"):
                raise ValueError("latency_unit must be s or ms")
        else:
            item.update(dict.fromkeys(fields))
        result[key] = item
    return result


def _pair(sim, execution):
    out = {k: sim[k] for k in ("id", "config_name", "group", "split", "mode")}
    reasons = []
    for name in ("tier", "correct", "cost_usd"):
        left, right = sim[name], execution[name]
        out["simulation_" + name], out["execution_" + name] = left, right
        comparable = left is not None and right is not None
        out[name + "_comparable"] = comparable
        out[name + "_mismatch"] = left != right if comparable else None
        if name != "tier":
            out[name + "_delta"] = float(right) - float(left) if comparable else None
        if not comparable:
            reasons.append(name + "_missing")
        elif left != right:
            reasons.append(name + "_changed")
    for side, row in (("simulation", sim), ("execution", execution)):
        for field in ("latency_value", "latency_kind", "latency_scope", "latency_unit"):
            out[side + "_" + field] = row[field]
    latency_delta = None
    signature = None
    if sim["latency_value"] is None or execution["latency_value"] is None:
        reasons.append("latency_missing")
    elif any(sim[k] != execution[k] for k in ("latency_kind", "latency_scope")):
        reasons.append("latency_incompatible")
    else:
        signature = (sim["latency_kind"], sim["latency_scope"])
        left = sim["latency_value"] / (1000 if sim["latency_unit"] == "ms" else 1)
        right = execution["latency_value"] / (1000 if execution["latency_unit"] == "ms" else 1)
        latency_delta = right - left
        if latency_delta != 0:
            reasons.append("latency_changed")
    out.update(latency_delta_s=latency_delta, latency_signature=signature,
               latency_comparable=latency_delta is not None, reasons=reasons)
    return out


def _summary(records):
    metrics = {}
    for name in ("tier", "correct", "cost_usd", "latency"):
        eligible = [r for r in records if r[name + "_comparable"]]
        metric = {"n_eligible_pairs": len(eligible),
                  "n_paired": len(records),
                  "coverage_of_paired": len(eligible) / len(records) if records else None}
        if name == "latency":
            signatures = sorted({r["latency_signature"] for r in eligible})
            metric["strata"] = [
                {"kind": kind, "scope": scope,
                 "n_eligible_pairs": len(values),
                 "mean_delta_s": math.fsum(values) / len(values)}
                for kind, scope in signatures
                for values in [[r["latency_delta_s"] for r in eligible
                                if r["latency_signature"] == (kind, scope)]]]
            metric["mean_delta_s"] = (
                metric["strata"][0]["mean_delta_s"] if len(signatures) == 1 else None)
        else:
            metric["n_mismatch"] = sum(r[name + "_mismatch"] for r in eligible)
            if name != "tier":
                metric["mean_delta"] = (math.fsum(r[name + "_delta"] for r in eligible)
                                        / len(eligible) if eligible else None)
        metrics[name] = metric
    return metrics


def reconcile_simulation_execution(simulation, execution):
    """Return JSON-serializable tables and complete-case metric denominators.

    Join on (config_name, string ID), reject conflicting provenance. Configuration
    identity must be supplied by the caller, never inferred from router names.
    Unknown/incompatible observations appear in the mismatch table as reasons,
    not as incorrect answers or zero spend. No confidence intervals are computed.
    """
    left, right = _index(simulation), _index(execution)
    provenance = {}
    for row in list(left.values()) + list(right.values()):
        value = (row["group"], row["split"])
        if row["id"] in provenance and provenance[row["id"]] != value:
            raise ValueError(f"conflicting group/split for id: {row['id']}")
        provenance[row["id"]] = value
    paired = sorted(left.keys() & right.keys())
    for key in paired:
        if left[key]["mode"] != right[key]["mode"]:
            raise ValueError(f"conflicting mode for key: {key}")
    records = [_pair(left[key], right[key]) for key in paired]
    key_rows = lambda keys: [{"config_name": c, "id": i} for c, i in sorted(keys)]
    return {
        "delta_direction": "execution - simulation", "n_simulation": len(left),
        "n_execution": len(right), "n_paired": len(paired),
        "simulation_only": key_rows(left.keys() - right.keys()),
        "execution_only": key_rows(right.keys() - left.keys()),
        "records": records, "mismatches": [r for r in records if r["reasons"]],
        "metrics": _summary(records),
        "by_config": {c: _summary([r for r in records if r["config_name"] == c])
                      for c in sorted({c for c, _ in left.keys() | right.keys()})},
    }
