"""Offline MATH gold QA: reproducible question-only samples and blind evidence.

Sampling never uses the answer, explanation, or predicted difficulty. One row
per level/topic is selected for a predefined cyclic split schedule. This is a
coverage batch, not a proportional estimate of population error rates.
"""
from __future__ import annotations

from hashlib import sha256
import json

import pandas as pd

from src.data_adapters import content_hash

LEVELS = (2, 3, 4, 5)
TOPICS = ("algebra", "counting_and_probability", "geometry", "intermediate_algebra",
          "number_theory", "prealgebra", "precalculus")
SPLITS = ("train", "val", "test")
SAMPLE_FIELDS = ("id", "source", "source_revision", "content_sha256", "group_id",
                 "level", "source_config", "split", "question_en", "question",
                 "review_status")


def select_math_gold_sample(dataset: pd.DataFrame, *, seed: int,
                            excluded_ids=(), split_offset: int = 0) -> pd.DataFrame:
    """Return 28 fresh questions with all answer-bearing fields omitted.

    Raise rather than silently relaxing missing strata or repeated groups.
    IDs, source revision and full-content hash bind later evidence to the input.
    """
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("Seed must be integer")
    if isinstance(split_offset, bool) or not isinstance(split_offset, int) or split_offset not in range(len(SPLITS)):
        raise ValueError("Split offset must be 0, 1 or 2, chosen before viewing gold")
    required = set(SAMPLE_FIELDS) | {"status", "selected", "language"}
    if not required <= set(dataset.columns) or dataset.id.duplicated().any():
        raise ValueError("Unique IDs and complete sampling provenance required")
    pool = dataset.loc[dataset.source.eq("math_vi") & dataset.review_status.eq("not_reviewed")
                       & dataset.status.eq("eligible") & dataset.selected.eq(True) & dataset.language.eq("vi")
                       & ~dataset.id.isin(set(excluded_ids))].copy()
    selected, groups = [], set()
    for index, (level, topic) in enumerate((level, topic) for level in LEVELS for topic in TOPICS):
        split = SPLITS[(index + split_offset) % len(SPLITS)]
        candidates = pool.loc[pool.level.eq(level) & pool.source_config.eq(topic)
                              & pool.split.eq(split) & ~pool.group_id.isin(groups)]
        if candidates.empty:
            raise ValueError(f"Missing fresh stratum: {level}/{topic}/{split}")
        row = min(candidates.to_dict("records"),
                  key=lambda r: (sha256(f"{seed}:{r['id']}".encode()).hexdigest(), r["id"]))
        if row["content_sha256"] != content_hash(row):
            raise ValueError(f"Content hash mismatch: {row['id']}")
        if not all(isinstance(row[k], str) and row[k].strip()
                   for k in ("id", "source_revision", "question_en", "question", "group_id")):
            raise ValueError("Nonempty question and provenance strings required")
        selected.append({key: row[key] for key in SAMPLE_FIELDS})
        groups.add(row["group_id"])
    return pd.DataFrame(selected, columns=SAMPLE_FIELDS)


def validate_blind_solutions(sample: pd.DataFrame, solutions: pd.DataFrame) -> dict:
    """Check hash/ID coverage and explicit pre-gold working; never grade answers.

    The workflow freezes this file's SHA-256 before opening source gold. These
    fields document the review process; they cannot prove cognitive independence.
    """
    required = {"id", "content_sha256", "derived_answer", "derivation",
                "cross_check", "gold_seen", "review_method"}
    if sample.empty or not required <= set(solutions.columns):
        raise ValueError("Complete nonempty blind solution evidence required")
    if sample.id.duplicated().any() or solutions.id.duplicated().any() or set(sample.id) != set(solutions.id):
        raise ValueError("Blind solution ID coverage mismatch")
    by_id = sample.set_index("id")
    for row in solutions.to_dict("records"):
        if row["content_sha256"] != by_id.loc[row["id"], "content_sha256"]:
            raise ValueError("Stale blind solution hash")
        if row["gold_seen"] is not False or row["review_method"] != "assistant_session_not_independent":
            raise ValueError("Blind review must declare gold unseen and self-review scope")
        if not all(isinstance(row[k], str) and row[k].strip()
                   for k in ("derived_answer", "derivation", "cross_check")):
            raise ValueError("Nonempty answer, derivation and cross-check required")
    return {"status": "PASS", "solution_rows": len(solutions), "grading_performed": False,
            "independent_reviewers": 0, "human_reviewers": 0}


def records_jsonl(frame: pd.DataFrame) -> str:
    """Stable UTF-8 JSONL; preserve IDs/answers as strings on read-back."""
    return "".join(json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
                   for row in frame.to_dict("records"))
