"""Offline correctness-pair evidence, not routing errors or human conclusions.

SHA-256 checks integrity only, not authenticity. Keep a trusted original outside
the editable workflow. All input payloads are retained to audit denominators;
export only to a location approved for the sensitivity of those payloads.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

from eval.error_analysis import analyze_non_monotonicity

PAIRS = (("local", "flash"), ("local", "pro"), ("flash", "pro"))


def _normal(value: Any) -> Any:
    if isinstance(value, Mapping):
        if not all(isinstance(k, str) for k in value):
            raise ValueError("Payload keys must be strings")
        return {k: _normal(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normal(v) for v in value]
    if isinstance(value, np.generic):
        return _normal(value.item())
    if value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        if math.isnan(value):
            return None  # Missing, never an observed False.
        raise ValueError("Infinite payload value")
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise ValueError(f"Unsupported payload type: {type(value).__name__}")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def payload_hash(payload: Mapping[str, Any]) -> str:
    """Hash canonical JSON (UTF-8); missing pandas/numpy scalars become null."""
    return hashlib.sha256(_json(_normal(payload)).encode("utf-8")).hexdigest()


def build_review_packet(
    rows: Sequence[Mapping[str, Any]] | pd.DataFrame,
) -> dict[str, Any]:
    """Export every observed weaker-True/stronger-False pair, without sampling.

    IDs must already be unique nonblank strings across ALL source rows. The
    same ID may match multiple pairs. Missing/nonboolean correctness is unknown;
    no correctness is inferred from any other tier. No gold/label is changed.
    """
    if isinstance(rows, pd.DataFrame):
        rows = rows.to_dict(orient="records")
    inputs = [_normal(row) for row in rows]
    seen = set()
    for row in inputs:
        if not isinstance(row, dict):
            raise ValueError("Each source row must be a mapping")
        identity = row.get("id")
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError("Source ID must be a nonempty string")
        if identity in seen:
            raise ValueError("Duplicate source ID")
        seen.add(identity)
        if row.get("source") is not None and not isinstance(row["source"], str):
            raise ValueError("Source must be a string or missing")

    analysis = analyze_non_monotonicity(inputs)
    summary = {"n_rows": analysis["n_rows"], "overall": analysis["overall"],
               "by_source": analysis["by_source"].to_dict(orient="records")}
    by_id = {row["id"]: row for row in inputs}
    cases = []
    for weak, strong in PAIRS:
        metric = f"{weak}_ok_{strong}_wrong"
        for identity in summary["overall"][f"{metric}_ids"]:
            row = by_id[identity]
            cases.append({
                "id": identity, "pair": [weak, strong], "source": row.get("source"),
                "observed_correctness": {tier: row.get(f"correct_{tier}")
                                         for tier in ("local", "flash", "pro")},
                "denominator": summary["overall"][f"{metric}_denominator"],
                "source_payload": _normal(row), "payload_hash": payload_hash(row),
                "review_status": "not_reviewed",
            })
    packet = {"schema": "nonmonotonic-review-v1", "inputs": inputs,
              "summary": _normal(summary), "cases": cases}
    packet["packet_hash"] = payload_hash(packet)
    return packet


def validate_review_packet(packet: dict[str, Any]) -> dict[str, int]:
    """Recompute summary, cases and hashes from inputs; no review claims accepted.

    This is not authentication: a party can replace inputs and recompute hashes.
    Comparison with a separately trusted original is necessary for provenance.
    """
    try:
        expected = build_review_packet(packet["inputs"])
        if _json(packet) != _json(expected):
            raise ValueError("Packet evidence, summary or hash mismatch")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Malformed nonmonotonic review packet") from exc
    return {"n_input": len(packet["inputs"]), "n_cases": len(packet["cases"]),
            "n_not_reviewed": len(packet["cases"])}


def export_review_packet(packet: dict[str, Any], path: str | Path) -> Path:
    """Write validated JSON exclusively; never overwrite an existing packet."""
    validate_review_packet(packet)
    path = Path(path)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(_json(packet) + "\n")
    return path


def load_review_packet(path: str | Path) -> dict[str, Any]:
    packet = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_review_packet(packet)
    return packet
