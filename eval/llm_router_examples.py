"""Offline R5 example audit. Importing this module performs no I/O.

Snapshot identity is supplied by the caller, not inferred from module comments.
Only ID, question and split fields are inspected in records; no answer is used.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from hashlib import sha256
import re
from typing import Any


def _question_hash(question: Any) -> str | None:
    return sha256(question.encode("utf-8")).hexdigest() if isinstance(question, str) else None


def validate_examples(
    records: Iterable[Mapping[str, Any]],
    examples: Iterable[Mapping[str, Any]],
    *,
    snapshot: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Return a JSON-ready audit, without mutating inputs or rendering a prompt.

    Required caller provenance: nonempty ``snapshot_id`` and 64-hex ``sha256``
    identifying the input snapshot bytes. The caller must verify that digest
    against its input; this function receives records, not the original bytes.
    Full snapshot records are needed to establish ID uniqueness. Equality is
    exact Python string equality; UTF-8 hashes use no text normalization.
    """
    findings: list[dict[str, Any]] = []

    def finding(code: str, **details: Any) -> None:
        findings.append({"code": code, **details})

    provenance = {}
    if isinstance(snapshot, Mapping):
        # Allowlist metadata so unrelated fields (including gold) cannot leak.
        for key in ("snapshot_id", "sha256", "path", "manifest_sha256"):
            if isinstance(snapshot.get(key), str):
                provenance[key] = snapshot[key]
    if not provenance.get("snapshot_id", "").strip():
        finding("missing_snapshot_id")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", provenance.get("sha256", "")):
        finding("missing_or_invalid_snapshot_sha256")

    index = defaultdict(list)
    n_records = 0
    for position, record in enumerate(records):
        n_records += 1
        if not isinstance(record, Mapping):
            finding("invalid_record", record_index=position)
            continue
        record_id = record.get("id")
        if not isinstance(record_id, str) or not record_id.strip():
            finding("invalid_record_id", record_index=position)
            continue
        index[record_id].append(record)

    items = list(examples)
    if len(items) != 6:
        finding("example_count", expected=6, actual=len(items))
    seen: Counter = Counter()
    bands: Counter = Counter()
    audited = []
    for position, example in enumerate(items):
        if not isinstance(example, Mapping):
            finding("invalid_example", example_index=position)
            continue
        example_id = example.get("id")
        valid_id = isinstance(example_id, str) and bool(example_id.strip())
        if not valid_id:
            finding("invalid_example_id", example_index=position)
        else:
            seen[example_id] += 1
            if seen[example_id] > 1:
                finding("duplicate_example_id", id=example_id, example_index=position)
        difficulty = example.get("difficulty")
        if type(difficulty) is not int or not 1 <= difficulty <= 5:
            finding("invalid_difficulty", example_index=position)
        else:
            bands["easy" if difficulty <= 2 else "medium" if difficulty == 3 else "hard"] += 1
        question = example.get("question")
        if not isinstance(question, str) or not question:
            finding("invalid_example_question", example_index=position)
        matches = index.get(example_id, []) if valid_id else []
        entry = {
            "example_index": position,
            "id": example_id if valid_id else None,
            "difficulty": difficulty if type(difficulty) is int else None,
            "question_sha256": _question_hash(question),
            "snapshot_matches": len(matches),
            "split": None,
            "snapshot_question_sha256": None,
            "question_exact_match": None,
        }
        if not matches:
            finding("missing_snapshot_id_match", example_index=position, id=entry["id"])
        elif len(matches) != 1:
            finding("duplicate_snapshot_id", id=entry["id"], count=len(matches))
        else:
            record = matches[0]
            split = record.get("split")
            entry["split"] = split if isinstance(split, str) else None
            if split != "train":
                finding("not_train", id=entry["id"], split=entry["split"])
            original = record.get("question")
            entry["snapshot_question_sha256"] = _question_hash(original)
            entry["question_exact_match"] = isinstance(original, str) and isinstance(question, str) and original == question
            if not entry["question_exact_match"]:
                finding("question_mismatch", id=entry["id"])
        audited.append(entry)
    distribution = {band: bands[band] for band in ("easy", "medium", "hard")}
    if distribution != {"easy": 2, "medium": 2, "hard": 2}:
        finding("difficulty_distribution", expected={"easy": 2, "medium": 2, "hard": 2}, actual=distribution)
    return {
        "schema_version": 1,
        "status": "FAIL" if findings else "PASS",
        "scope": "structure_and_caller_supplied_snapshot_provenance_only",
        "snapshot": provenance,
        "snapshot_digest_verified": False,
        "n_records": n_records,
        "n_examples": len(items),
        "n_unique_example_ids": len(seen),
        "difficulty_distribution": distribution,
        "examples": audited,
        "n_findings": len(findings),
        "findings": findings,
    }
