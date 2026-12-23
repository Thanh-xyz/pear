"""Pure, exact-text few-shot/evaluation intersection audit; no I/O or inference."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from hashlib import sha256
from typing import Any

from eval.llm_router_examples import validate_examples


def _hash(question: str) -> str:
    return sha256(question.encode("utf-8")).hexdigest()


def _group(record: Mapping[str, Any]) -> str | None:
    value = record.get("group_id")
    return value if isinstance(value, str) and value.strip() else None


def validate_example_overlap(
    records: Iterable[Mapping[str, Any]],
    examples: Iterable[Mapping[str, Any]],
    evaluation_records: Iterable[Mapping[str, Any]],
    *,
    snapshot: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Validate AP054 provenance first, then audit caller's evaluation scope.

    IDs and groups must be nonempty, unpadded strings (missing/blank groups
    are unknown, never equal). Example groups come from snapshot records,
    not unverified example metadata. No normalization, answer access, digest
    verification, file reads or mutation occurs. FAIL means invalid inputs or
    an overlap; PASS is limited to supplied records and available group IDs.
    An empty evaluation scope is allowed and explicitly counted as empty.
    """
    records, examples = list(records), list(examples)
    provenance = validate_examples(records, examples, snapshot=snapshot)
    evaluation = list(evaluation_records)
    findings: list[dict[str, Any]] = []
    result = {
        "schema_version": 1,
        "status": "FAIL",
        "scope": "caller_supplied_evaluation_exact_id_question_and_available_group",
        "snapshot_digest_verified": False,
        "provenance": provenance,
        "n_examples": len(examples),
        "n_evaluation_records": len(evaluation),
        "overlap_checked": False,
        "group_coverage": None,
        "n_findings": 0,
        "findings": findings,
    }
    if provenance["status"] != "PASS":
        findings.append({"code": "example_provenance_failed"})
        result["n_findings"] = len(findings)
        return result

    index = {r["id"]: r for r in records if isinstance(r, Mapping)}
    originals = [index[e["id"]] for e in examples]
    seen: Counter = Counter()
    for position, row in enumerate(evaluation):
        if not isinstance(row, Mapping):
            findings.append({"code": "invalid_evaluation_record", "evaluation_index": position})
            continue
        row_id = row.get("id")
        question = row.get("question")
        digest = _hash(question) if isinstance(question, str) else None
        details = {"evaluation_index": position, "question_sha256": digest}
        if not isinstance(row_id, str) or not row_id.strip() or row_id != row_id.strip():
            findings.append({"code": "invalid_evaluation_id", **details})
        else:
            seen[row_id] += 1
            if seen[row_id] > 1:
                findings.append({"code": "duplicate_evaluation_id", "evaluation_id": row_id, **details})
        if not isinstance(question, str) or not question:
            findings.append({"code": "invalid_evaluation_question", **details})

    for side, rows in (("example", originals), ("evaluation", evaluation)):
        for position, row in enumerate(rows):
            if not isinstance(row, Mapping):
                continue
            group = row.get("group_id")
            if group is not None and (
                not isinstance(group, str) or (group.strip() and group != group.strip())
            ):
                findings.append({"code": "invalid_group_id", "side": side, "record_index": position})
    if findings:
        result["n_findings"] = len(findings)
        return result

    result["group_coverage"] = {
        "n_examples_with_group": sum(_group(r) is not None for r in originals),
        "n_evaluation_with_group": sum(_group(r) is not None for r in evaluation),
    }
    for example in originals:
        for row in evaluation:
            kinds = []
            if example["id"] == row["id"]:
                kinds.append("id_overlap")
            if example["question"] == row["question"]:
                kinds.append("question_overlap")
            if _group(example) is not None and _group(example) == _group(row):
                kinds.append("group_overlap")
            for code in kinds:
                findings.append({
                    "code": code,
                    "example_id": example["id"],
                    "evaluation_id": row["id"],
                    "example_question_sha256": _hash(example["question"]),
                    "evaluation_question_sha256": _hash(row["question"]),
                })
    result.update(
        status="FAIL" if findings else "PASS",
        overlap_checked=True,
        n_findings=len(findings),
    )
    return result
