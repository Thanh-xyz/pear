"""Synthetic, not_reviewed step-localization diagnostics; no model calls.

Step IDs are 1-based. Gold marks false statements, not only root causes:
downstream false statements count even when caused by an earlier error.
Localization is a sidecar annotation, never parsed from production `loi`.
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy

import pandas as pd


FIXTURES = [
    {"id": "clean", "question": "Tính 2 + 3 rồi nhân 2.",
     "steps": ["2 + 3 = 5", "5 × 2 = 10", "Kết quả là 10"],
     "error_steps": [], "review_status": "not_reviewed", "source": "synthetic"},
    {"id": "first", "question": "Tính 2 + 3.",
     "steps": ["2 + 3 = 6", "2 và 3 đều là số nguyên", "3 > 2"],
     "error_steps": [1], "review_status": "not_reviewed", "source": "synthetic"},
    {"id": "middle", "question": "Tính 3 × 4.",
     "steps": ["3 × 4 = 4 + 4 + 4", "4 + 4 + 4 = 11", "4 là số chẵn"],
     "error_steps": [2], "review_status": "not_reviewed", "source": "synthetic"},
    {"id": "multiple", "question": "Tính 8 / 2 rồi cộng 1.",
     "steps": ["8 / 2 = 5", "5 + 1 = 7", "Kết quả là 7"],
     "error_steps": [1, 2, 3], "review_status": "not_reviewed", "source": "synthetic"},
]


def fixtures():
    """Return an isolated, deterministic fixture copy."""
    return deepcopy(FIXTURES)


def fixture_hash(rows):
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def _steps(value, size):
    if value is None:
        return None
    if not isinstance(value, list) or any(type(x) is not int or not 1 <= x <= size for x in value):
        raise ValueError("step annotations must be lists of 1-based integer step IDs")
    if len(value) != len(set(value)):
        raise ValueError("duplicate step ID")
    return set(value)


def _rate(count, denominator):
    return {"count": count, "denominator": denominator,
            "rate": count / denominator if denominator else None}


def summarize(rows, observations):
    """Compare explicit sidecars keyed by fixture ID, without inferring text.

    Detection denominator: known-wrong fixtures with a valid production verdict.
    Localization denominator: known-wrong fixtures with a valid verdict AND
    explicit localization annotation. Missing/null annotation stays unknown;
    an explicit [] is an observed empty prediction. Localization additionally
    requires rejection, so an acceptance cannot count as successful localization.
    Coverage counts always accompany conditional rates (avoid hiding missingness).
    """
    ids = [r["id"] for r in rows]
    if any(not isinstance(i, str) or not i for i in ids) or len(ids) != len(set(ids)):
        raise ValueError("fixture IDs must be unique nonempty strings")
    if set(observations) - set(ids):
        raise ValueError("observation for unknown fixture")
    detail = []
    for row in rows:
        if not isinstance(row["steps"], list) or not row["steps"] or any(
            not isinstance(s, str) or not s for s in row["steps"]
        ):
            raise ValueError("steps must be nonempty text list")
        gold = _steps(row.get("error_steps"), len(row["steps"]))
        observation = observations.get(row["id"], {})
        response = observation.get("response")
        valid = (isinstance(response, dict) and not observation.get("error")
                 and type(response.get("hop_le")) is bool
                 and ("loi" not in response or isinstance(response["loi"], str)))
        predicted = _steps(observation.get("localized_steps"), len(row["steps"]))
        wrong = None if gold is None else bool(gold)
        detected = (not response["hop_le"]) if valid and wrong is True else None
        eligible = wrong is True and valid and predicted is not None
        detail.append({"id": row["id"], "wrong": wrong, "verdict_known": valid,
                       "annotation_known": predicted is not None,
                       "detected_wrong": detected,
                       "localizes_any": bool(detected and gold & predicted) if eligible else None,
                       "localizes_exact": bool(detected and gold == predicted) if eligible else None,
                       "false_rejection": (not response["hop_le"]) if valid and wrong is False else None})
    frame = pd.DataFrame(detail)
    def metric(name):
        values = [r[name] for r in detail if r[name] is not None]
        return _rate(sum(values), len(values))
    return {"source": "synthetic", "review_status": "not_reviewed",
            "fixture_sha256": fixture_hash(rows), "n_total": len(rows),
            "n_wrong": sum(r["wrong"] is True for r in detail),
            "n_gold_unknown": sum(r["wrong"] is None for r in detail),
            "n_verdict_unknown": sum(not r["verdict_known"] for r in detail),
            "n_localization_unknown_wrong": sum(r["wrong"] is True and
                (not r["verdict_known"] or not r["annotation_known"]) for r in detail),
            "detection": metric("detected_wrong"),
            "localize_any": metric("localizes_any"),
            "localize_exact": metric("localizes_exact"),
            "false_rejection": metric("false_rejection"),
            "details": frame.to_dict(orient="records")}


def demo():
    rows = fixtures()
    precise = {r["id"]: {"response": {"hop_le": not bool(r["error_steps"]),
                                       "loi": "Có lỗi" if r["error_steps"] else ""},
                         "localized_steps": r["error_steps"]} for r in rows}
    imprecise = deepcopy(precise)
    for identity, steps in {"first": [3], "middle": [1], "multiple": [1]}.items():
        imprecise[identity]["localized_steps"] = steps
    missing = deepcopy(precise)
    for observation in missing.values():
        del observation["localized_steps"]
    return {name: summarize(rows, values) for name, values in
            [("precise", precise), ("imprecise", imprecise), ("unannotated", missing)]}


if __name__ == "__main__":
    print(json.dumps(demo(), ensure_ascii=False, indent=2, allow_nan=False))
