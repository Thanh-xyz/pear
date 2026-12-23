"""Offline comparison of full review submissions against one trusted packet.

No voting, gold updates, or authentication: explicit ``reviewed`` statuses are
reported claims, not proof of human review. Comments are compared literally,
never interpreted as mathematical agreement/disagreement.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

import pandas as pd

from eval.error_review import validate_review_packet, validate_reviews

LONG_COLUMNS = ["submission_id", "id", "source_hash", "reviewer", "review_status", "comment"]
CASE_COLUMNS = ["id", "source_hash", "n_submissions", "n_reviews", "n_not_reviewed",
                "n_distinct_review_contents", "needs_reconciliation"]
CONFLICT_COLUMNS = ["id", "source_hash", "n_reviews", "n_distinct_review_contents",
                    "submission_ids", "reason"]


def merge_reviews(
    reference: dict[str, Any],
    submissions: Iterable[tuple[str, dict[str, Any]]],
) -> dict[str, Any]:
    """Validate every (explicit submission ID, edited packet), then compare.

    Use an iterable of pairs, NOT a mapping (which could silently overwrite
    duplicate keys). IDs must be nonblank strings, compared exactly; they are
    never inferred from file paths or reviewer names. All submission/case rows
    are retained, including drafts and identical reviews. Output order is
    lexical by case ID, then submission ID, independent of submission order.

    ``n_reviews`` counts rows explicitly marked reviewed, not unique people.
    ``n_cases_with_review`` counts cases with at least one such row. A case
    needs reconciliation only when its explicit reviews contain multiple exact
    comments (including whitespace differences). Reviewer differences alone do
    not imply conflicting content. Draft comments do not count as reviews or
    conflicts, but remain available in ``reviews``. Missing draft reviewers
    remain literal empty/blank strings; reviewed rows without a reviewer are
    rejected by the existing packet validator. No packet schema is changed.

    The caller must supply a trusted reference. Hashes establish matching
    evidence, not reviewer identity or independent/human review. Neither inputs
    nor gold/splits are changed. Empty submissions still validate the reference
    and return all reference cases as having no submitted review.
    """
    validate_review_packet(reference)
    if isinstance(submissions, (Mapping, str, bytes)):
        raise ValueError("Expected an iterable of (submission_id, edited packet) pairs")
    checked = []
    seen = set()
    for item in submissions:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            raise ValueError("Expected (submission_id, edited packet) pairs")
        submission_id, edited = item
        if not isinstance(submission_id, str) or not submission_id.strip():
            raise ValueError("Submission IDs must be nonblank strings")
        if submission_id in seen:
            raise ValueError("Duplicate submission ID")
        seen.add(submission_id)
        # No aggregation before all submitted packets pass this reference check.
        validate_reviews(reference, edited)
        checked.append((submission_id, edited))

    records = [
        {"submission_id": submission_id, **{key: case[key] for key in LONG_COLUMNS[1:]}}
        for submission_id, edited in checked for case in edited["cases"]
    ]
    reviews = pd.DataFrame(records, columns=LONG_COLUMNS, dtype=object)
    reviews = reviews.sort_values(["id", "submission_id"], kind="stable").reset_index(drop=True)
    reviewed = reviews.loc[reviews["review_status"].eq("reviewed")]
    groups = {case_id: group for case_id, group in reviewed.groupby("id", sort=True)}
    case_rows, conflicts = [], []
    for case in sorted(reference["cases"], key=lambda row: row["id"]):
        group = groups.get(case["id"])
        n_reviews = len(group) if group is not None else 0
        n_contents = int(group["comment"].nunique()) if group is not None else 0
        case_rows.append({"id": case["id"], "source_hash": case["source_hash"],
                          "n_submissions": len(checked), "n_reviews": n_reviews,
                          "n_not_reviewed": len(checked) - n_reviews,
                          "n_distinct_review_contents": n_contents,
                          "needs_reconciliation": n_contents > 1})
        if n_contents > 1:
            conflicts.append({"id": case["id"], "source_hash": case["source_hash"],
                              "n_reviews": n_reviews, "n_distinct_review_contents": n_contents,
                              "submission_ids": tuple(group["submission_id"]),
                              "reason": "different_review_comments"})

    by_case = pd.DataFrame(case_rows, columns=CASE_COLUMNS, dtype=object)
    conflict_frame = pd.DataFrame(conflicts, columns=CONFLICT_COLUMNS, dtype=object)
    n_with_review = int(by_case["n_reviews"].gt(0).sum())
    return {
        "packet_hash": reference["packet_hash"],
        "n_selected": len(reference["cases"]), "n_submissions": len(checked),
        "n_rows": len(reviews), "n_reviews": len(reviewed),
        "n_not_reviewed_rows": len(reviews) - len(reviewed),
        "n_missing_reviewer_rows": int(reviews["reviewer"].str.strip().eq("").sum()),
        "n_cases_with_review": n_with_review,
        "n_cases_without_review": len(by_case) - n_with_review,
        "n_cases_requiring_reconciliation": len(conflict_frame),
        "reviews": reviews, "by_case": by_case, "conflicts": conflict_frame,
    }
