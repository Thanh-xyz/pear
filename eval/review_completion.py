"""Evidence-bound completion counts, not mathematical or human-review verdicts."""
from __future__ import annotations

import json
from typing import Any

import pandas as pd

from eval.error_review import ROUTES, validate_reviews

UNKNOWN = "<unknown>"
_COUNTS = ["selected", "reviewed", "not_reviewed", "coverage"]


def _bucket(value: Any) -> str:
    if value is None or (isinstance(value, str) and not value.strip()):
        return UNKNOWN
    # Preserve literal source names (including 'NA') and reviewer identifiers.
    return value if isinstance(value, str) else json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _counts(frame: pd.DataFrame) -> dict[str, Any]:
    selected = len(frame)
    reviewed = int(frame["review_status"].eq("reviewed").sum())
    return {"selected": selected, "reviewed": reviewed,
            "not_reviewed": selected - reviewed,
            "coverage": reviewed / selected if selected else None}


def summarize_review_completion(reference: dict[str, Any], edited: dict[str, Any]) -> dict[str, Any]:
    """Validate the trusted-reference pair BEFORE counting explicit statuses.

    n_input is packet-wide, not a count of selected/reviewed cases. by_route
    keeps available/requested/shortfall separate; coverage is reviewed/selected,
    completion_requested is reviewed/requested (null for a zero denominator).
    Source/reviewer tables describe selected cases only: unsampled source and
    reviewer distributions cannot be recovered from packet metadata.

    A reviewer name and comment prove neither human identity nor mathematical
    correctness. Comments are never parsed. No gold updates are produced.
    Hashes check integrity against the caller's trusted reference, not identity
    or authentication. Missing/blank source/reviewer values use <unknown>.
    """
    validated = validate_reviews(reference, edited)
    meta = reference["metadata"]
    columns = ["id", "source_hash", "route", "source", "reviewer", "review_status"]
    frame = pd.DataFrame([
        {key: _bucket(case[key]) if key in ("source", "reviewer") else case[key]
         for key in columns} for case in edited["cases"]
    ], columns=columns, dtype=object)
    route_rows = []
    for route in ROUTES:
        counts = _counts(frame.loc[frame["route"].eq(route)])
        requested = meta["requested"][route]
        route_rows.append({"route": route, "available": meta["available"][route],
                           "requested": requested, **counts,
                           "shortfall": meta["shortfall"][route],
                           "completion_requested": counts["reviewed"] / requested if requested else None})

    def table(keys: list[str]) -> pd.DataFrame:
        records = []
        for values, group in frame.groupby(keys, sort=True, dropna=False):
            if not isinstance(values, tuple):
                values = (values,)
            records.append({**dict(zip(keys, values)), **_counts(group)})
        return pd.DataFrame(records, columns=[*keys, *_COUNTS], dtype=object)

    return {
        "packet_hash": reference["packet_hash"], "n_input": meta["n_input"],
        "n_selected": validated["n_rows"], "n_reviewed": validated["n_reviewed"],
        "n_not_reviewed": validated["n_not_reviewed"],
        "by_route": pd.DataFrame(route_rows, dtype=object),
        "by_source": table(["route", "source"]),
        "by_reviewer": table(["route", "reviewer"]),
        "by_source_reviewer": table(["route", "source", "reviewer"]),
        "pending": frame.loc[frame["review_status"].eq("not_reviewed"), columns].reset_index(drop=True).copy(),
    }
