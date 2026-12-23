"""Offline, evidence-bound manual review packets; never applies reviews to labels.

Keep an untouched packet as the trusted reference and edit only review_status,
reviewer and comment in a copy. validate_reviews(reference, edited) checks the
copy against that reference (hashes are integrity checks, not authentication).
CSV has a metadata row followed by cases; structured cells contain JSON.
IDs must already be strings: lost leading zeros cannot be recovered here.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd

from eval.error_analysis import classify_route_error, sample_error_cases

REVIEW_FIELDS = ("review_status", "reviewer", "comment")
PROVENANCE = ("source", "split", "group", "group_id")
IMMUTABLE_FIELDS = ("id", "question", "predicted_tier", "label", "route",
                    *PROVENANCE, "source_payload", "source_hash")
CASE_FIELDS = (*IMMUTABLE_FIELDS, *REVIEW_FIELDS)
TEXT_FIELDS = {"id", "question", "label", "route", "source_hash", *REVIEW_FIELDS}
ROUTES = ("under_route", "over_route")


def _normal(value: Any) -> Any:
    """Detach JSON-safe source evidence without altering strings or math text."""
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("Source keys must be strings")
        return {key: _normal(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normal(item) for item in value]
    if isinstance(value, np.generic):
        return _normal(value.item())
    if value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and not np.isfinite(value):
        raise ValueError("Non-finite source values are not supported; use explicit null")
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    raise ValueError(f"Unsupported source type: {type(value).__name__}")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _identity(row: Mapping[str, Any]) -> None:
    for field in ("id", "question"):
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise ValueError(f"{field} must be a nonempty string")
    if "predicted_tier" not in row or "label" not in row:
        raise ValueError("Missing prediction/label identity")


def _case(source: dict[str, Any], route: str) -> dict[str, Any]:
    return {"id": source["id"], "question": source["question"],
            "predicted_tier": source["predicted_tier"], "label": str(source["label"]),
            "route": route, **{key: source.get(key) for key in PROVENANCE},
            "source_payload": copy.deepcopy(source), "source_hash": _hash(source),
            "review_status": "not_reviewed", "reviewer": "", "comment": ""}


def _sealed(packet: dict[str, Any]) -> dict[str, Any]:
    return {"metadata": packet["metadata"], "cases": [
        {key: case[key] for key in IMMUTABLE_FIELDS} for case in packet["cases"]]}


def build_review_packet(
    rows: Sequence[Mapping[str, Any]] | pd.DataFrame, *, n_under: int = 30,
    n_over: int = 20, seed: int = 42,
) -> dict[str, Any]:
    """Reuse sample_error_cases on numeric routing codes; report shortages.

    All input rows require unique string IDs, question text and prediction/label
    keys, even when excluded from the under/over pools. Unknown codes retain the
    sampler's exclusion semantics. Source payloads are JSON-safe snapshots.
    """
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if isinstance(rows, pd.DataFrame):
        rows = rows.to_dict(orient="records")
    sources = [_normal(row) for row in rows]
    seen = set()
    for row in sources:
        _identity(row)
        if row["id"] in seen:
            raise ValueError("Duplicate source ID")
        seen.add(row["id"])
    samples = sample_error_cases(sources, n_under=n_under, n_over=n_over, seed=int(seed))
    # Use original evidence, not the sampler's review_status-reset copies.
    by_id = {row["id"]: row for row in sources}
    cases = [_case(by_id[row["id"]], route) for route in ROUTES for row in samples[route]]
    available = {route: sum(classify_route_error(row["predicted_tier"], row["label"]) == route
                            for row in sources) for route in ROUTES}
    requested = {"under_route": int(n_under), "over_route": int(n_over)}
    selected = {route: len(samples[route]) for route in ROUTES}
    packet = {"metadata": {"schema": "error-review-v1", "seed": int(seed),
                            "n_input": len(sources), "available": available,
                            "requested": requested, "selected": selected,
                            "shortfall": {r: max(0, requested[r] - selected[r]) for r in ROUTES}},
              "cases": cases}
    packet["packet_hash"] = _hash(_sealed(packet))
    validate_review_packet(packet)
    return packet


def validate_review_packet(packet: dict[str, Any]) -> dict[str, int]:
    """Check structure, source hashes and reviewer fields without changing input.

    For returned reviews use validate_reviews as well: a self-consistent digest
    alone cannot establish that the document matches the original packet.
    """
    try:
        if set(packet) != {"metadata", "cases", "packet_hash"}:
            raise ValueError("Unexpected packet fields")
        meta = packet["metadata"]
        if set(meta) != {"schema", "seed", "n_input", "available", "requested", "selected", "shortfall"}:
            raise ValueError("Unexpected metadata fields")
        if meta["schema"] != "error-review-v1" or not isinstance(packet["cases"], list):
            raise ValueError("Unsupported packet schema")
        for key in ("seed", "n_input"):
            if type(meta[key]) is not int or meta[key] < 0:
                raise ValueError("Invalid metadata count/seed")
        for key in ("available", "requested", "selected", "shortfall"):
            if set(meta[key]) != set(ROUTES) or any(type(v) is not int or v < 0 for v in meta[key].values()):
                raise ValueError("Invalid route counts")
        seen = set()
        reviewed = 0
        counts = dict.fromkeys(ROUTES, 0)
        for case in packet["cases"]:
            if set(case) != set(CASE_FIELDS):
                raise ValueError("Unexpected case fields")
            source = case["source_payload"]
            _identity(source)
            route = classify_route_error(source["predicted_tier"], source["label"])
            if route not in ROUTES:
                raise ValueError("Case is not an under/over-route")
            expected = _case(source, route)
            if _json({k: case[k] for k in IMMUTABLE_FIELDS}) != _json({k: expected[k] for k in IMMUTABLE_FIELDS}):
                raise ValueError("Immutable payload/source hash mismatch")
            if case["id"] in seen:
                raise ValueError("Duplicate packet ID")
            seen.add(case["id"])
            counts[route] += 1
            if any(not isinstance(case[key], str) for key in REVIEW_FIELDS):
                raise ValueError("Reviewer fields must be strings")
            if case["review_status"] not in ("not_reviewed", "reviewed"):
                raise ValueError("Invalid explicit review_status")
            if case["review_status"] == "reviewed":
                if not case["reviewer"].strip() or not case["comment"].strip():
                    raise ValueError("Reviewed cases require reviewer and comment")
                reviewed += 1
        for route in ROUTES:
            if (counts[route] != meta["selected"][route]
                    or counts[route] != min(meta["requested"][route], meta["available"][route])
                    or meta["shortfall"][route] != max(0, meta["requested"][route] - counts[route])):
                raise ValueError("Inconsistent route counts")
        if sum(meta["available"].values()) > meta["n_input"]:
            raise ValueError("Inconsistent input count")
        if packet["packet_hash"] != _hash(_sealed(packet)):
            raise ValueError("Packet hash mismatch")
        return {"n_rows": len(seen), "n_reviewed": reviewed, "n_not_reviewed": len(seen) - reviewed}
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("Malformed review packet") from exc


def validate_reviews(reference: dict[str, Any], edited: dict[str, Any]) -> dict[str, int]:
    """Require a full one-to-one packet match; no dataset/gold update is returned."""
    validate_review_packet(reference)
    summary = validate_review_packet(edited)
    if _json(_sealed(reference)) != _json(_sealed(edited)):
        raise ValueError("Reviews do not match the trusted packet")
    return summary


def export_review_packet(packet: dict[str, Any], path: str | Path) -> Path:
    """Write a new UTF-8 JSONL/CSV file, refusing to overwrite existing evidence.

    CSV text columns are literal text (read with this module, not type inference);
    other columns are JSON. The first data row is packet metadata. Prefer JSONL
    for untrusted spreadsheet formula-like source text.
    """
    validate_review_packet(packet)
    path = Path(path)
    header = {key: packet[key] for key in ("metadata", "packet_hash")}
    if path.suffix.lower() == ".jsonl":
        content = "\n".join(_json(row) for row in [header, *packet["cases"]]) + "\n"
    elif path.suffix.lower() == ".csv":
        columns = ["record_type", "metadata", *CASE_FIELDS]
        records = [{"record_type": "metadata", "metadata": _json(header)}]
        records += [{"record_type": "case", **{
            key: case[key] if key in TEXT_FIELDS else _json(case[key]) for key in CASE_FIELDS
        }} for case in packet["cases"]]
        content = pd.DataFrame(records, columns=columns).fillna("").to_csv(index=False)
    else:
        raise ValueError("Expected .jsonl or .csv")
    with path.open("x", encoding="utf-8", newline="") as handle:
        handle.write(content)
    return path


def _strict_json(text: str, *, location: str) -> Any:
    """Reject ambiguous objects/non-finite numbers before packet validation.

    Diagnostics deliberately omit keys and values: both can contain source text.
    Hooks apply recursively, including objects inside arrays in source_payload.
    """
    def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate object key")
            result[key] = value
        return result

    def constant(_token: str) -> Any:
        raise ValueError("non-finite number")

    def finite_float(token: str) -> float:
        value = float(token)
        if not np.isfinite(value):
            raise ValueError("non-finite number")
        return value

    try:
        return json.loads(text, object_pairs_hook=object_pairs,
                          parse_constant=constant, parse_float=finite_float)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{location}: invalid JSON at line {exc.lineno}, column {exc.colno}") from None
    except ValueError as exc:
        # Only fixed hook diagnostics may be exposed, not decoder input snippets.
        reason = str(exc) if str(exc) in ("duplicate object key", "non-finite number") else "invalid JSON number"
        raise ValueError(f"{location}: {reason}") from None


def load_review_packet(path: str | Path) -> dict[str, Any]:
    """Load and validate without pandas numeric/NA inference on text columns."""
    path = Path(path)
    try:
        if path.suffix.lower() == ".jsonl":
            with path.open(encoding="utf-8") as handle:
                records = [_strict_json(line, location=f"JSONL line {number}")
                           for number, line in enumerate(handle, start=1)]
            header, cases = records[0], records[1:]
        elif path.suffix.lower() == ".csv":
            frame = pd.read_csv(path, dtype=str, keep_default_na=False)
            if list(frame.columns) != ["record_type", "metadata", *CASE_FIELDS] or frame.empty:
                raise ValueError("Invalid CSV packet header")
            records = frame.to_dict(orient="records")
            if records[0]["record_type"] != "metadata" or any(records[0][k] for k in CASE_FIELDS):
                raise ValueError("Invalid CSV metadata row")
            header = _strict_json(records[0]["metadata"], location="CSV record 1, column metadata")
            cases = []
            for number, row in enumerate(records[1:], start=2):
                if row["record_type"] != "case" or row["metadata"]:
                    raise ValueError("Invalid CSV case row")
                cases.append({key: row[key] if key in TEXT_FIELDS else _strict_json(
                    row[key], location=f"CSV record {number}, column {key}")
                              for key in CASE_FIELDS})
        else:
            raise ValueError("Expected .jsonl or .csv")
        if set(header) != {"metadata", "packet_hash"}:
            raise ValueError("Invalid packet header")
        packet = {**header, "cases": cases}
        validate_review_packet(packet)
        return packet
    except (IndexError, TypeError, KeyError, pd.errors.EmptyDataError) as exc:
        raise ValueError("Malformed packet file") from exc
