"""Descriptive ID-paired correctness at two declared, already locked points.

No routing-label inference, threshold search, significance test or selection.
Provenance is supplied by the caller, not independently attested here.
"""
from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Mapping

import numpy as np
import pandas as pd

CELLS = ("both_correct", "only_a_correct", "only_b_correct", "both_wrong",
         "missing_observation")


def _metadata(value):
    if not isinstance(value, Mapping):
        raise ValueError("Explicit metadata mapping required")
    result = copy.deepcopy(dict(value))
    for key in ("alias", "operating_point", "split"):
        if not isinstance(result.get(key), str) or not result[key].strip():
            raise ValueError(f"Nonempty metadata string required: {key}")
    if result["split"] not in ("train", "val", "test"):
        raise ValueError("Invalid split")
    if not isinstance(result.get("provenance"), Mapping) or not result["provenance"]:
        raise ValueError("Explicit nonempty provenance mapping required")
    try:
        json.dumps(result, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("Metadata must be finite JSON declarations") from exc
    return result


def _frame(rows, meta):
    frame = pd.DataFrame(rows).copy(deep=True)
    if not frame.columns.is_unique or not {"id", "correct"} <= set(frame.columns):
        raise ValueError("Unique columns including id and correct required")
    if not frame["id"].map(lambda v: isinstance(v, str) and bool(v.strip())).all():
        raise ValueError("IDs must be nonempty strings (no coercion)")
    if frame["id"].duplicated().any():
        raise ValueError("Duplicate ID")
    for key in ("alias", "operating_point", "split"):
        if key in frame and not frame[key].map(
            lambda v: isinstance(v, str) and v == meta[key]
        ).all():
            raise ValueError(f"Row {key} conflicts with metadata")
    def normalize(value):
        if isinstance(value, (bool, np.bool_)):
            return bool(value)
        if pd.api.types.is_scalar(value) and pd.isna(value):
            return None
        raise ValueError("Correctness must be boolean or null, never a routing label")
    frame["correct"] = pd.Series(
        [normalize(v) for v in frame["correct"]], index=frame.index, dtype=object)
    return frame.set_index("id")["correct"]


def analyze_router_pair(a, b, *, metadata_a, metadata_b):
    """Return summary, five-cell table, all per-ID pairs and review ID lists.

    Each input is a DataFrame/record table with string ``id`` and nullable
    boolean ``correct``. Other columns (including label=3) do not determine
    correctness. Optional alias/operating_point/split columns must agree with
    metadata. Metadata requires alias, operating_point (opaque locked-point
    identifier), split and nonempty JSON provenance. Same split and exact ID
    sets are mandatory; unequal scope is an error, not missing correctness.

    Cell rates use full scope. Accuracy/delta use complete pairs only; strict
    full-scope accuracy/delta remain null unless all pairs are observed.
    Empty scopes are allowed with null rates. Inputs are never modified.
    """
    ma, mb = _metadata(metadata_a), _metadata(metadata_b)
    if ma["alias"] == mb["alias"]:
        raise ValueError("Distinct router aliases required")
    if ma["split"] != mb["split"]:
        raise ValueError("Different split")
    left, right = _frame(a, ma), _frame(b, mb)
    if set(left.index) != set(right.index):
        raise ValueError("Different ID scope")
    ids = sorted(left.index)
    grouped = {cell: [] for cell in CELLS}
    records = []
    missing_a = missing_b = missing_both = 0
    for identifier in ids:
        ca, cb = left.at[identifier], right.at[identifier]
        missing_a += ca is None
        missing_b += cb is None
        missing_both += ca is None and cb is None
        cell = ("missing_observation" if ca is None or cb is None else
                "both_correct" if ca and cb else "only_a_correct" if ca else
                "only_b_correct" if cb else "both_wrong")
        grouped[cell].append(identifier)
        records.append(dict(id=identifier, correct_a=ca, correct_b=cb, cell=cell,
                            review_status="not_reviewed"))
    n = len(ids)
    complete = n - len(grouped["missing_observation"])
    ac = len(grouped["both_correct"]) + len(grouped["only_a_correct"])
    bc = len(grouped["both_correct"]) + len(grouped["only_b_correct"])
    delta = (ac - bc) / complete if complete else None
    summary = dict(scope_rows=n, complete_pairs=complete,
                   complete_pair_coverage=complete / n if n else None,
                   missing_a=missing_a, missing_b=missing_b, missing_both=missing_both,
                   missing_either=n - complete,
                   accuracy_a_complete_pair=ac / complete if complete else None,
                   accuracy_b_complete_pair=bc / complete if complete else None,
                   delta_accuracy_complete_pair=delta,
                   delta_accuracy_full_scope=delta if n and complete == n else None,
                   accuracy_denominator="complete_pairs",
                   sorted_scope_ids_sha256=hashlib.sha256(json.dumps(
                       ids, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest())
    return {"metadata_a": ma, "metadata_b": mb, "summary": summary,
            "cells": pd.DataFrame([
                dict(cell=cell, count=len(grouped[cell]), scope_rows=n,
                     scope_rate=len(grouped[cell]) / n if n else None,
                     ids=list(grouped[cell])) for cell in CELLS], dtype=object),
            "ids_by_cell": grouped,
            "pairs": pd.DataFrame(records, columns=[
                "id", "correct_a", "correct_b", "cell", "review_status"], dtype=object)}
