"""ID-aligned synthetic difficulty agreement, not routing correctness. No inference."""
from __future__ import annotations

from numbers import Integral

import pandas as pd

from src.routers.llm_router import difficulty_to_tier


# Authored before analysis; immutable ID/rating pairs (not model observations).
REFERENCE = (("s01", 1), ("s02", 2), ("s03", 3), ("s04", 4), ("s05", 5), ("s06", 3))
WITHIN_TIER = (("s01", 2), ("s02", 2), ("s03", 3), ("s04", 5), ("s05", 5), ("s06", 3))
ACROSS_BOUNDARY = (("s01", 1), ("s02", 3), ("s03", 4), ("s04", 4), ("s05", 5), ("s06", 3))
TIER_NAMES = ("local", "flash", "pro")


def fixture_frame(rows):
    """Return a fresh frame; immutable fixtures cannot be changed by callers."""
    return pd.DataFrame(rows, columns=["id", "difficulty"])


def _validate(frame, name):
    if not isinstance(frame, pd.DataFrame):
        raise ValueError(f"{name}: expected pandas DataFrame")
    if not frame.columns.is_unique or not {"id", "difficulty"} <= set(frame.columns):
        raise ValueError(f"{name}: missing or duplicate id/difficulty columns")
    if frame.empty:
        raise ValueError(f"{name}: empty input has no metric denominator")
    if not all(isinstance(v, str) and v.strip() for v in frame["id"]):
        raise ValueError(f"{name}: id must be a nonempty string")
    if frame["id"].duplicated().any():
        raise ValueError(f"{name}: duplicate id")
    for identifier, value in zip(frame["id"], frame["difficulty"]):
        if isinstance(value, bool) or not isinstance(value, Integral) or not 1 <= value <= 5:
            raise ValueError(f"{name}: id={identifier}: difficulty must be integer 1–5; missing/parse failure forbidden")
    validated = frame[["id", "difficulty"]].copy()
    # Values are now proven integral and in 1–5, so signed int64 conversion
    # is lossless even for uint64/nullable unsigned input. Normalize before
    # subtraction: unsigned subtraction would wrap before abs() can help.
    validated["difficulty"] = validated["difficulty"].astype("int64")
    return validated


def compare_difficulties(reference, candidate):
    """Strict full-ID join. Invalid/missing ratings raise, never fall back to Pro.

    All scalar rates/means use the same n_ids denominator. Matrix cells are
    counts over n_ids, rows=reference and columns=candidate, including zeros.
    """
    reference = _validate(reference, "reference")
    candidate = _validate(candidate, "candidate")
    if set(reference["id"]) != set(candidate["id"]):
        raise ValueError("reference/candidate id sets differ (missing or extra id)")
    paired = reference.merge(candidate, on="id", validate="one_to_one", suffixes=("_reference", "_candidate"))
    paired = paired.sort_values("id").reset_index(drop=True)
    for side in ("reference", "candidate"):
        # Existing production mapping only; never construct LLMRouter/client.
        paired[f"tier_{side}"] = paired[f"difficulty_{side}"].map(
            lambda value: TIER_NAMES[difficulty_to_tier(int(value))]
        )
    paired["absolute_difference"] = (paired["difficulty_reference"] - paired["difficulty_candidate"]).abs()
    paired["exact_agreement"] = paired["absolute_difference"].eq(0)
    paired["tier_changed"] = paired["tier_reference"].ne(paired["tier_candidate"])
    n = len(paired)
    exact = int(paired["exact_agreement"].sum())
    error = int(paired["absolute_difference"].sum())
    changed = int(paired["tier_changed"].sum())
    summary = pd.DataFrame([{
        "n_ids": n, "exact_count": exact, "exact_denominator": n,
        "exact_agreement": exact / n,
        "absolute_error_sum": error, "mae_denominator": n, "ordinal_mae": error / n,
        "tier_change_count": changed, "tier_change_denominator": n,
        "tier_change_rate": changed / n,
    }])

    def matrix(field, levels):
        table = pd.crosstab(paired[f"{field}_reference"], paired[f"{field}_candidate"])
        return table.reindex(index=levels, columns=levels, fill_value=0)

    return {
        "summary": summary, "paired": paired,
        "difficulty_matrix": matrix("difficulty", range(1, 6)),
        "tier_matrix": matrix("tier", TIER_NAMES),
    }


def run_example():
    reference = fixture_frame(REFERENCE)
    return {
        name: compare_difficulties(reference, fixture_frame(rows))
        for name, rows in (("within_tier", WITHIN_TIER), ("across_boundary", ACROSS_BOUNDARY))
    }


def main():
    print("SYNTHETIC ONLY: agreement is not correctness or true-label routing accuracy.")
    print("All metrics/matrices use n_ids; matrices are counts, rows=reference, columns=candidate.")
    print("Mapping: 1–2/local, 3/flash, 4–5/pro; live cost/latency/usage=unknown.")
    for name, tables in run_example().items():
        for label, table in tables.items():
            print(f"\n{name}: {label}\n{table.to_string(index=label != 'summary')}")


if __name__ == "__main__":
    main()
