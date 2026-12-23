"""Synthetic-only partial identification, separate from complete-pair bootstrap."""
from collections.abc import Mapping, Sequence
import json

import pandas as pd


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _index(records, scope):
    if isinstance(records, pd.DataFrame):
        records = records.to_dict("records")
    indexed = {}
    for row in records:
        if not isinstance(row, Mapping) or not _text(row.get("id")):
            raise ValueError("each record must have a nonempty string id")
        identity = row["id"]
        if identity in indexed:
            raise ValueError(f"duplicate id: {identity}")
        if identity not in scope:
            raise ValueError(f"id outside explicit scope: {identity}")
        correct = row.get("correct")
        if correct is pd.NA:
            correct = None
        if correct is not None and type(correct) is not bool:
            raise ValueError("correct must be bool or null")
        # A failed/missing response never becomes an observed wrong answer,
        # even if a stale correctness flag accompanies the response.
        for field in ("error", "answer_text"):
            value = row.get(field)
            if value is not None and value is not pd.NA and not isinstance(value, str):
                raise ValueError(f"{field} must be string or null")
        error, answer = row.get("error"), row.get("answer_text")
        failed = isinstance(error, str) and bool(error)
        empty = "answer_text" in row and (
            answer is None or answer is pd.NA or not answer.strip())
        indexed[identity] = None if failed or empty else correct
    return indexed


def compare_missing_outcome_bounds(left, right, *, scope_ids):
    """ID-weighted right-minus-left accuracy bounds on an explicit finite scope.

    Inputs are one configuration each, with unique verbatim string IDs. Unknown
    binary outcomes are unrestricted, independently of each other. No completion
    is returned or written into the caller's logs. This is NOT a confidence
    interval, bootstrap, or unbiased population estimator.
    """
    if (not isinstance(scope_ids, Sequence) or isinstance(scope_ids, (str, bytes))
            or not scope_ids or any(not _text(i) for i in scope_ids)):
        raise ValueError("scope_ids must be an explicit nonempty sequence of string IDs")
    scope = set(scope_ids)
    if len(scope) != len(scope_ids):
        raise ValueError("duplicate scope id")
    left, right = _index(left, scope), _index(right, scope)
    pairs, low_total, high_total, observed_total = [], 0, 0, 0
    complete_ids = []
    for identity in sorted(scope):
        a, b = left.get(identity), right.get(identity)
        low = (int(b) if b is not None else 0) - (int(a) if a is not None else 1)
        high = (int(b) if b is not None else 1) - (int(a) if a is not None else 0)
        low_total += low
        high_total += high
        if a is not None and b is not None:
            complete_ids.append(identity)
            observed_total += int(b) - int(a)
        def state(index, value):
            return "absent" if identity not in index else "unknown" if value is None else "known"
        pairs.append({"id": identity, "left_state": state(left, a),
                      "right_state": state(right, b)})
    n, complete = len(scope), len(complete_ids)
    def counts(index):
        return {"n_present": len(index), "n_absent": n - len(index),
                "n_present_unknown": sum(v is None for v in index.values()),
                "n_known": sum(v is not None for v in index.values())}
    return {
        "delta_direction": "right - left", "unit": "accuracy fraction",
        "method": "worst-case descriptive bounds for binary correctness; not CI",
        "scope_ids": sorted(scope), "n_scope": n,
        "left": counts(left), "right": counts(right), "pairs": pairs,
        "complete_pairs": {"delta": observed_total / complete if complete else None,
                           "n": complete, "coverage_of_scope": complete / n,
                           "ids": complete_ids},
        "full_scope": {"n": n, "lower": low_total / n, "upper": high_total / n},
    }


def synthetic_example():
    """Asymmetric missingness: complete-case +1, full-scope [-0.5, +0.25]."""
    left = [{"id": "001", "correct": False}] + [
        {"id": str(i), "correct": True} for i in (2, 3, 4)]
    right = [{"id": "001", "correct": True}, {"id": "2", "correct": None}]
    return compare_missing_outcome_bounds(left, right, scope_ids=["001", "2", "3", "4"])


if __name__ == "__main__":
    print(json.dumps(synthetic_example(), indent=2, allow_nan=False))
