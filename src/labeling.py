"""Hash-bound offline response validation and nullable routing labels."""
from __future__ import annotations

from hashlib import sha256
import json
import math
from pathlib import Path
import re

import pandas as pd

from src.answer_extract import grade
from src.data_adapters import content_hash
from src.manual_adjudication import record_sha256, validate_reviews, validate_source_provenance

TIERS = ("local", "flash", "pro")
LATENCY_SCOPE = "generate_end_to_end_including_limiter_counting_retries"


def read_jsonl_strict(path):
    path = Path(path)
    if not path.exists():
        return []
    result = []
    def invalid_constant(value):
        raise ValueError("Non-finite JSON constant")
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line, parse_constant=invalid_constant)
        except ValueError as exc:
            raise ValueError(f"Malformed JSONL in {path.name} at line {line_no}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"JSONL object required in {path.name} at line {line_no}")
        result.append(row)
    return result


def load_dataset(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError("Dataset file is required")
    manifest_path = path.with_name("manifest.json")
    if not manifest_path.is_file():
        raise ValueError("Version manifest is required for labels")
    manifest = json.loads(manifest_path.read_text())
    version = manifest.get("version")
    if not isinstance(version, str) or Path(version).name != version or version in {".", ".."}:
        raise ValueError("Invalid dataset version")
    dataset_hash = sha256(path.read_bytes()).hexdigest()
    entry = next((e for e in manifest.get("files", []) if e.get("path") == path.name), None)
    if not entry or entry.get("sha256") != dataset_hash or entry.get("size_bytes") != path.stat().st_size:
        raise ValueError("Dataset differs from version manifest")
    rows = read_jsonl_strict(path)
    required = {"id", "question", "gold", "answer_type", "source", "split"}
    if not rows or any(not required.issubset(r) for r in rows):
        raise ValueError("Dataset rows are empty or missing required columns")
    if any(not isinstance(r["id"], str) or not r["id"] or not isinstance(r["gold"], str)
           or not isinstance(r["question"], str) or r["answer_type"] not in {"number", "mcq", "expr"}
           for r in rows):
        raise ValueError("Dataset ID/gold/question types or answer_type are invalid")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Dataset IDs must be unique")
    return pd.DataFrame(rows), dict(dataset_version=version, dataset_sha256=dataset_hash,
                                    dataset_manifest_sha256=sha256(manifest_path.read_bytes()).hexdigest())


def validate_contract(contract, identity):
    if not isinstance(contract, dict):
        raise ValueError("Response contract must be an object")
    if any(contract.get(k) != v for k, v in identity.items()) or contract.get("tier_order") != list(TIERS):
        raise ValueError("Response contract differs from dataset identity or routing tier order")
    tiers = contract.get("tiers", {})
    if not isinstance(tiers, dict) or set(tiers) != set(TIERS):
        raise ValueError("Response contract must specify exactly local/flash/pro")
    for spec in tiers.values():
        if not isinstance(spec, dict) or not isinstance(spec.get("model"), str) or not spec["model"]:
            raise ValueError("Contract needs explicit model identities")
        if not re.fullmatch(r"[0-9a-f]{64}", str(spec.get("generation_config_sha256", ""))):
            raise ValueError("Contract needs generation-config SHA-256 for every tier")


def _number(value, *, integer=False):
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0 or (integer and int(value) != value):
        raise ValueError("Invalid nonnegative telemetry")
    return int(value) if integer else float(value)


def build_labels(dataset, identity, responses, *, contract=None, scope_ids=None,
                 manual_review_path=None, response_paths=None, include_provenance=False):
    """Only complete triples of valid, contract-bound answers receive labels.

    Cost/token coverage is independent of answer validity. Missing telemetry stays
    null even when an answer can be graded. No reference model is substituted.
    A manual ledger is opt-in and requires actual response paths. Its new view
    retains automatic/logged verdicts and review hashes; default output is raw.
    """
    frame = pd.DataFrame(dataset).copy()
    by_id = {r["id"]: r for r in frame.to_dict("records")}
    if len(by_id) != len(frame):
        raise ValueError("Duplicate dataset IDs")
    if set(responses) - set(TIERS):
        raise ValueError("Unexpected response tier")
    scope = list(by_id) if scope_ids is None else list(scope_ids)
    if not scope or len(set(scope)) != len(scope) or set(scope) - set(by_id):
        raise ValueError("Scope must contain unique known dataset IDs")
    if contract is not None:
        validate_contract(contract, identity)
    elif any(responses.get(tier) for tier in TIERS):
        raise ValueError("Existing logs require an explicit model/config response contract")
    manual_index, manual_summary = {}, None
    trace_fields = ("automatic_pred", "automatic_correct", "logged_pred", "logged_correct",
                    "grade_source", "manual_review_id", "manual_reviewer", "manual_review_method",
                    "manual_human_review", "manual_independent_reviewer", "response_record",
                    "response_text_sha256", "response_record_sha256", "raw_response_file_sha256",
                    "manual_review_ledger_sha256", "manual_source_review_ledger_sha256",
                    "manual_disposition", "manual_evidence")
    provenance_enabled = include_provenance or manual_review_path is not None
    file_hashes = {}
    if provenance_enabled:
        if contract is None or response_paths is None:
            raise ValueError("Manual review requires an existing ledger, contract and actual response paths")
        if set(response_paths) - set(TIERS):
            raise ValueError("Unexpected response path tier")
        for tier in TIERS:
            file = response_paths.get(tier)
            if file is not None and Path(file).is_file():
                file = Path(file)
                if record_sha256(read_jsonl_strict(file)) != record_sha256(responses.get(tier, [])):
                    raise ValueError("Response paths differ from supplied records")
                file_hashes[tier] = sha256(file.read_bytes()).hexdigest()
            elif responses.get(tier):
                raise ValueError("Actual response file is missing")
    if manual_review_path is not None:
        review_path = Path(manual_review_path)
        if not review_path.is_file():
            raise ValueError("Manual review ledger is missing")
        reviews = read_jsonl_strict(review_path)
        validate_source_provenance(reviews, review_path, read_jsonl_strict)
        manual_index, manual_summary = validate_reviews(
            reviews, by_id=by_id, identity=identity, responses=responses,
            contract=contract, scope=set(scope), file_hashes=file_hashes)
        manual_summary.update(ledger_sha256=sha256(review_path.read_bytes()).hexdigest(),
                              response_file_sha256=file_hashes, applied_records=0)
    indexes, findings = {}, []
    record_counts, valid_counts = {}, {}
    for tier in TIERS:
        rows = responses.get(tier, [])
        indexes[tier] = {}
        record_counts[tier], valid_counts[tier] = len(rows), 0
        for line_no, row in enumerate(rows, 1):
            item = by_id.get(row.get("id"))
            if item is None or any(row.get(k) != v for k, v in identity.items()):
                raise ValueError(f"Response dataset identity mismatch in {tier}, record {line_no}")
            if row.get("question_content_sha256") != content_hash(item):
                raise ValueError(f"Question content hash mismatch in {tier}, record {line_no}")
            spec = contract["tiers"][tier]
            if (row.get("tier") != tier or row.get("model") != spec["model"]
                    or row.get("generation_config_sha256") != spec["generation_config_sha256"]):
                raise ValueError(f"Model/config/tier mismatch in {tier}, record {line_no}")
            if any(row.get(k) != item[k] for k in ("source", "split", "gold", "answer_type")):
                raise ValueError(f"Response dataset fields mismatch in {tier}, record {line_no}")
            def finding(code):
                findings.append(dict(id=item["id"], tier=tier, record=line_no, code=code))
            if row.get("error"):
                finding("response_error")
                continue
            if not isinstance(row.get("text"), str) or not row["text"].strip():
                finding("missing_text")
                continue
            if str(row.get("finish_reason", "")).upper() not in {"STOP", "EOS", "COMPLETED"}:
                finding("incomplete_or_unverified_finish")
                continue
            pred, correct = grade(row["text"], item["gold"], item["answer_type"])
            automatic_pred, automatic_correct = pred, correct
            manual = manual_index.get((tier, line_no))
            if pred is None:
                finding("no_extractable_answer")
                if manual is None:
                    continue
            elif type(row.get("correct")) is not bool or row["correct"] != correct or row.get("pred") != pred:
                finding("logged_grade_disagrees_with_shared_grader")
                if manual is None:
                    continue
            if manual is not None:
                pred, correct = manual["manual_pred"], manual["manual_correct"]
                manual_summary["applied_records"] += 1
            telemetry = {}
            extra = {} if row.get("extra") is None else row["extra"]
            if not isinstance(extra, dict):
                raise ValueError("Response extra metadata must be an object")
            for key in ("cost_usd", "input_tokens", "output_tokens", "thinking_tokens", "latency_s"):
                unknown = key != "latency_s" and bool(extra.get("usage_missing"))
                unknown |= key == "cost_usd" and bool(extra.get("prior_attempt_usage_unknown"))
                unknown |= key == "latency_s" and extra.get("latency_scope") != LATENCY_SCOPE
                try:
                    telemetry[key] = None if unknown else _number(row.get(key), integer=key.endswith("_tokens"))
                except ValueError:
                    finding("invalid_telemetry_" + key)
                    telemetry[key] = None
            indexes[tier][item["id"]] = dict(correct=bool(correct), pred=pred, **telemetry)
            if provenance_enabled:
                indexes[tier][item["id"]].update(
                    automatic_pred=automatic_pred, automatic_correct=automatic_correct,
                    logged_pred=row.get("pred"), logged_correct=row.get("correct"),
                    grade_source="manual_adjudication" if manual else "automatic",
                    manual_review_id=manual["review_id"] if manual else None,
                    manual_reviewer=manual["reviewer"] if manual else None,
                    manual_review_method=manual["review_method"] if manual else None,
                    manual_human_review=manual["human_review"] if manual else None,
                    manual_independent_reviewer=manual["independent_reviewer"] if manual else None,
                    manual_review_ledger_sha256=manual_summary["ledger_sha256"] if manual else None,
                    manual_source_review_ledger_sha256=manual["source_review_ledger_sha256"] if manual else None,
                    manual_disposition=manual["disposition"] if manual else None,
                    manual_evidence=manual["evidence"] if manual else None,
                    raw_response_file_sha256=file_hashes.get(tier),
                    response_record=line_no, response_text_sha256=sha256(row["text"].encode()).hexdigest(),
                    response_record_sha256=record_sha256(row))
            valid_counts[tier] += 1
    result = []
    for identifier in scope:
        item = by_id[identifier]
        out = {k: item.get(k) for k in ("id", "source", "split", "group_id", "answer_type", "gold")}
        out.update(identity, question_content_sha256=content_hash(item))
        complete = all(identifier in indexes[t] for t in TIERS)
        for tier in TIERS:
            response = indexes[tier].get(identifier)
            out[f"response_status_{tier}"] = "valid" if response else "missing_or_invalid"
            for field in ("correct", "pred", "cost_usd", "latency_s", "input_tokens", "output_tokens", "thinking_tokens"):
                out[f"{field}_{tier}"] = response[field] if response else None
            if provenance_enabled:
                for field in trace_fields:
                    out[f"{field}_{tier}"] = response[field] if response else None
        out["label"] = next((i for i, t in enumerate(TIERS) if out[f"correct_{t}"]), 3) if complete else None
        out["label_status"] = "assigned" if complete else "missing_valid_response"
        out["need_strong"] = out["label"] >= 2 if complete else None
        result.append(out)
    labels = pd.DataFrame(result)
    labels["label"] = pd.array(labels["label"], dtype="Int64")
    labels["need_strong"] = pd.array(labels["need_strong"], dtype="boolean")
    for tier in TIERS:
        labels[f"correct_{tier}"] = pd.array(labels[f"correct_{tier}"], dtype="boolean")
    assigned = labels["label"].notna()
    scope_set = set(scope)
    per_tier = {tier: dict(response_records=record_counts[tier], valid_records=valid_counts[tier],
                           valid_unique_ids=len(indexes[tier]),
                           scope_valid_ids=sum(i in indexes[tier] for i in scope),
                           scope_missing_ids=sum(i not in indexes[tier] for i in scope)) for tier in TIERS}
    source_counts = labels.groupby(["source", "split"], dropna=False).size().reset_index(name="scope_rows")
    summary = dict(scope_rows=len(labels), assigned_rows=int(assigned.sum()),
                   unknown_rows=int((~assigned).sum()), tier_order=list(TIERS), per_tier=per_tier,
                   response_findings=len(findings),
                   response_findings_in_scope=sum(f["id"] in scope_set for f in findings),
                   finding_ids=len({f["id"] for f in findings}),
                   source_split_rows=source_counts.to_dict("records"),
                   label_counts={str(int(k)): int(v) for k, v in labels["label"].dropna().value_counts().items()},
                   nonmonotonic_local_correct_pro_wrong=(int((labels.loc[assigned, "correct_local"]
                         & ~labels.loc[assigned, "correct_pro"]).sum()) if assigned.any() else None),
                   nonmonotonic_denominator=int(assigned.sum()),
                   grading="src.answer_extract.grade; pilot manual grader review still required")
    if manual_summary is not None:
        manual_summary["scope_selected_manual_ids"] = {
            t: sum(indexes[t].get(i, {}).get("grade_source") == "manual_adjudication" for i in scope)
            for t in TIERS}
        summary["manual_adjudication"] = manual_summary
        summary["grading"] = "explicit manual snapshot + automatic grader; see per-row attribution"
    return labels, summary, findings
