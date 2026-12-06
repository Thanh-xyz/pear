"""Offline evaluation migration; preserve every original response and decision."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd

from src.answer_extract import GRADER_VERSION, grade_detailed
from src.labeling import read_jsonl_strict
from src.manual_adjudication import record_sha256, validate_source_provenance


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def load_gap_cases(path, *, root):
    """Verify case, raw, review and finding pins before evaluating a fixture."""
    rows = read_jsonl_strict(path)
    seen = set()
    cache = {}

    def pinned(reference, expected):
        target = (Path(root) / reference).resolve()
        if target not in cache:
            cache[target] = (digest(target), read_jsonl_strict(target))
        actual, records = cache[target]
        if actual != expected:
            raise ValueError("Fixture source hash drift")
        return records

    for row in rows:
        unsigned = {k: v for k, v in row.items() if k != "case_sha256"}
        if record_sha256(unsigned) != row.get("case_sha256"):
            raise ValueError("Fixture case hash drift")
        for key in ("expected_correct", "expected_automatic_correct", "prior_correct"):
            if type(row.get(key)) not in (bool, type(None)) or (
                    key == "expected_correct" and type(row.get(key)) is not bool):
                raise ValueError("Fixture verdict must be boolean or null")
        if ((row["expected_automatic_correct"] is None)
                != (row["expected_automatic_pred"] is None)):
            raise ValueError("Fixture unknown prediction/verdict must agree")
        if row["case_id"] in seen:
            raise ValueError("Duplicate fixture case")
        seen.add(row["case_id"])
        raw = pinned(row["raw_path"], row["raw_file_sha256"])
        index = row["response_record"]
        if type(index) is not int or not 1 <= index <= len(raw):
            raise ValueError("Invalid fixture response record")
        response = raw[index - 1]
        reviews = pinned(row["manual_review_ledger_path"], row["manual_review_ledger_sha256"])
        review = next((r for r in reviews if r["response_record"] == index), None)
        if (record_sha256(response) != row["response_record_sha256"]
                or review is None or record_sha256(review) != row["manual_review_record_sha256"]
                or sha256(response["text"].encode()).hexdigest() != row["response_text_sha256"]):
            raise ValueError("Fixture response/review hash drift")
        for key in ("id", "tier", "gold", "answer_type", "text"):
            if row[key] != response[key]:
                raise ValueError("Fixture response identity drift")
        if (row["expected_correct"] != review["manual_correct"]
                or row["expected_pred"] != review["manual_pred"]
                or row["prior_pred"] != response["pred"]
                or row["prior_correct"] != response["correct"]):
            raise ValueError("Fixture verdict provenance drift")
        findings = pinned(row["finding_path"], row["finding_file_sha256"])
        if not any(f["id"] == row["id"] and f["tier"] == row["tier"]
                   and f["kind"] == "automatic_grading_gap" for f in findings):
            raise ValueError("Fixture grading-gap finding missing")
    if not rows:
        raise ValueError("Empty gap fixture")
    return rows


def compare_gap_cases(cases):
    details = []
    for case in cases:
        actual = grade_detailed(case["text"], case["gold"], case["answer_type"])
        passed = all(actual[key] == case["expected_automatic_" + key]
                     for key in ("pred", "correct", "status"))
        details.append({**case, **{"current_" + k: v for k, v in actual.items()},
                        "contract_pass": passed})
    return pd.DataFrame(details)


def migrate_sources(manifest_path, output_dir):
    """Create derived snapshots; manual verdict/source decision provenance stays exact.

    This is evaluation migration, not a fresh semantic review. The normal shared
    validator must subsequently validate the derived manifest against dataset and
    contract. It continues to fail closed on any incompatible decision.
    """
    manifest_path, output_dir = Path(manifest_path).resolve(), Path(output_dir)
    original = json.loads(manifest_path.read_text())
    derived = deepcopy(original)
    if original.get("schema_version") != "response-sources-v1":
        raise ValueError("Unsupported source manifest")
    staged, detail = [], []
    for source in derived["sources"]:
        raw_path = (manifest_path.parent / source["path"]).resolve()
        ledger_path = (manifest_path.parent / source["manual_review_ledger"]).resolve()
        if digest(raw_path) != source["sha256"] or digest(ledger_path) != source["manual_review_sha256"]:
            raise ValueError("Source raw/review hash drift")
        raw, reviews = read_jsonl_strict(raw_path), read_jsonl_strict(ledger_path)
        validate_source_provenance(reviews, ledger_path, read_jsonl_strict)
        if len(raw) != len(reviews) or {r["id"] for r in raw} != set(source["ids"]):
            raise ValueError("Source response/review scope mismatch")
        targets, new_reviews = set(), []
        for review in reviews:
            index = review["response_record"]
            if type(index) is not int or not 1 <= index <= len(raw) or index in targets:
                raise ValueError("Invalid/duplicate review target")
            targets.add(index)
            row = raw[index - 1]
            if (review["response_record_sha256"] != record_sha256(row)
                    or review["response_text_sha256"] != sha256(row["text"].encode()).hexdigest()
                    or review["raw_response_file_sha256"] != source["sha256"]
                    or any(review[k] != row[k] for k in ("id", "tier", "gold", "answer_type"))):
                raise ValueError("Review response binding drift")
            actual = grade_detailed(row["text"], row["gold"], row["answer_type"])
            migrated = deepcopy(review)
            migrated.update(automatic_pred=actual["pred"], automatic_correct=actual["correct"],
                automatic_grader_version=GRADER_VERSION,
                automatic_grader_sha256=digest(Path(__file__).with_name("answer_extract.py")),
                evaluation_migration={"original_ledger": str(ledger_path),
                    "original_ledger_sha256": source["manual_review_sha256"],
                    "original_record_sha256": record_sha256(review),
                    "prior_automatic_pred": review["automatic_pred"],
                    "prior_automatic_correct": review["automatic_correct"],
                    "new_semantic_review": False})
            migrated["source_review_ledger_path"] = str(
                (ledger_path.parent / review["source_review_ledger_path"]).resolve())
            new_reviews.append(migrated)
            detail.append(dict(id=row["id"], tier=row["tier"], source=row["source"],
                split=row["split"], answer_type=row["answer_type"], gold=row["gold"],
                response_record=index, raw_path=str(raw_path),
                response_text_sha256=review["response_text_sha256"],
                logged_pred=row["pred"], logged_correct=row["correct"],
                manual_pred=review["manual_pred"], manual_correct=review["manual_correct"],
                **{"current_" + k: v for k, v in actual.items()},
                snapshot_changed=(review["automatic_pred"], review["automatic_correct"])
                                 != (actual["pred"], actual["correct"])))
        staged.append((source, raw_path, new_reviews))
    # Validate every source before materializing any derived output.
    output_dir.mkdir(parents=True, exist_ok=False)
    for i, (source, raw_path, reviews) in enumerate(staged):
        ledger = output_dir / f"source-{i + 1:02d}-derived-review.jsonl"
        with ledger.open("x", encoding="utf-8") as stream:
            for row in reviews:
                stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
        source.update(path=str(raw_path), manual_review_ledger=str(ledger.resolve()),
                      manual_review_sha256=digest(ledger))
    derived["evaluation_migration"] = dict(grader_version=GRADER_VERSION,
        original_manifest=str(manifest_path), original_manifest_sha256=digest(manifest_path),
        new_semantic_review=False, raw_modified=False)
    target = output_dir / "response-sources.json"
    write_json(target, derived)
    return pd.DataFrame(detail), target


def audit_followup(cases, details, *, root=Path(__file__).resolve().parents[1]):
    for case in cases:
        match = details.loc[(details.id == case["id"]) & (details.tier == case["tier"])
                            & (details.response_record == case["response_record"])]
        if len(match) != 1:
            raise ValueError("Gap fixture is outside migrated response scope")
        response = match.iloc[0]
        if (Path(response.raw_path).resolve() != (Path(root) / case["raw_path"]).resolve()
                or response.response_text_sha256 != case["response_text_sha256"]):
            raise ValueError("Gap fixture/migration response binding drift")
    compared = compare_gap_cases(cases)
    summaries = []
    for tier, group in details.groupby("tier", sort=False):
        summaries.append(dict(tier=tier, records=len(group),
            logged_correct=int(group.logged_correct.eq(True).sum()),
            logged_incorrect=int(group.logged_correct.eq(False).sum()),
            logged_unknown=int(group.logged_correct.isna().sum()),
            current_correct=int(group.current_correct.eq(True).sum()),
            current_incorrect=int(group.current_correct.eq(False).sum()),
            current_unknown=int(group.current_correct.isna().sum()),
            manual_correct=int(group.manual_correct.eq(True).sum()),
            snapshot_changes=int(group.snapshot_changed.sum())))
    summary = dict(status="PASS" if compared.contract_pass.all() else "FAIL",
        status_scope="fixture_contract_and_response_binding_only",
        derived_label_readiness="requires_shared_validator",
        grader_version=GRADER_VERSION, gap_records=len(compared),
        gap_unique_ids=int(compared.id.nunique()),
        automatic_resolved=int(compared.current_correct.notna().sum()),
        review_required=int(compared.current_correct.isna().sum()),
        fixture_contract_pass=int(compared.contract_pass.sum()),
        response_records=len(details), response_unique_ids=int(details.id.nunique()),
        snapshot_changes=int(details.snapshot_changed.sum()), per_tier=summaries,
        generation_requests=0, production_labels_written=False, new_semantic_review=False)
    return compared, summary
