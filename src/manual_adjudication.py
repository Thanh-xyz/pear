"""Validation for explicit, immutable manual-review snapshots; no inference."""
from hashlib import sha256
import json
import re
from pathlib import Path

from src.answer_extract import grade
from src.data_adapters import content_hash

SCHEMA = "manual-adjudication-v1"


def record_sha256(row):
    """Bind the entire parsed response, including nullable/logged telemetry."""
    return sha256(json.dumps(row, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def validate_source_provenance(reviews, ledger_path, reader):
    """Verify the original decision file and exact record, not just a hash claim."""
    cache = {}
    for review in reviews:
        reference = review.get("source_review_ledger_path")
        if not isinstance(reference, str) or not reference.strip():
            raise ValueError("Manual review: source review path is required")
        source = (Path(ledger_path).parent / reference).resolve()
        if source == Path(ledger_path).resolve() or not source.is_file():
            raise ValueError("Manual review: original source ledger is missing or self-referential")
        if source not in cache:
            cache[source] = (sha256(source.read_bytes()).hexdigest(), reader(source))
        digest, rows = cache[source]
        record = review.get("source_review_record")
        if digest != review.get("source_review_ledger_sha256"):
            raise ValueError("Manual review: source provenance file hash drift")
        if type(record) is not int or record < 1 or record > len(rows):
            raise ValueError("Manual review: invalid source provenance record")
        original = rows[record - 1]
        if record_sha256(original) != review.get("source_review_record_sha256"):
            raise ValueError("Manual review: source provenance record hash drift")
        fields = ("id", "question_content_sha256", "response_text_sha256", "raw_response_file_sha256",
                  "reviewer", "review_method", "human_review", "independent_reviewer",
                  "manual_correct", "disposition", "evidence")
        if (any(original.get(k) != review.get(k) for k in fields)
                or original.get("source_gold", original.get("gold")) != review.get("gold")
                or original.get("manual_pred", original.get("model_final_candidate")) != review.get("manual_pred")):
            raise ValueError("Manual review: decision differs from pinned source provenance")


def validate_reviews(reviews, *, by_id, identity, responses, contract, scope, file_hashes):
    """A snapshot has one decision per physical response; revoked never applies.

    File hashes are computed from actual files by the shared join. A review is
    not permission to repair errors, truncated responses, identity or telemetry.
    Reviewer assertions are attribution, not proof of independent/human review.
    """
    if not reviews:
        raise ValueError("Manual review snapshot must not be empty")
    index, review_ids, targets = {}, set(), set()
    revoked = 0
    for review in reviews:
        def reject(reason):
            raise ValueError("Manual review: " + reason)
        if review.get("schema_version") != SCHEMA:
            reject("unsupported schema")
        for field in ("review_id", "reviewer", "review_method", "evidence", "manual_pred"):
            if not isinstance(review.get(field), str) or not review[field].strip():
                reject("missing " + field)
        if review["review_id"] in review_ids:
            reject("duplicate review ID")
        review_ids.add(review["review_id"])
        tier, identifier, record = (review.get(k) for k in ("tier", "id", "response_record"))
        if not isinstance(identifier, str) or identifier not in scope or identifier not in by_id:
            reject("target is outside the requested scope")
        if tier not in contract["tiers"] or type(record) is not int or record < 1:
            reject("invalid tier/response record")
        target = (tier, record)
        if target in targets:
            reject("duplicate response target; use a replacement snapshot")
        targets.add(target)
        rows = responses.get(tier, [])
        if record > len(rows):
            reject("missing response")
        row, item = rows[record - 1], by_id[identifier]
        expected = {**identity, **contract["tiers"][tier], "id": identifier,
                    **{k: item[k] for k in ("source", "split", "gold", "answer_type")},
                    "question_content_sha256": content_hash(item)}
        if any(review.get(k) != v or row.get(k) != v for k, v in expected.items()):
            reject("dataset/question/model/config identity drift")
        if row.get("tier") != tier or row.get("error") or not isinstance(row.get("text"), str) or not row["text"].strip():
            reject("error or missing response text cannot be adjudicated")
        if str(row.get("finish_reason", "")).upper() not in {"STOP", "EOS", "COMPLETED"}:
            reject("incomplete response cannot be adjudicated")
        if (review.get("raw_response_file_sha256") != file_hashes.get(tier)
                or review.get("response_record_sha256") != record_sha256(row)
                or review.get("response_text_sha256") != sha256(row["text"].encode()).hexdigest()):
            reject("response file/record/text hash drift")
        if not re.fullmatch(r"[0-9a-f]{64}", str(review.get("source_review_ledger_sha256", ""))):
            reject("missing source review provenance hash")
        for flag in ("human_review", "independent_reviewer", "manual_correct"):
            if type(review.get(flag)) is not bool:
                reject("boolean required for " + flag)
        if review["reviewer"] == "assistant_session" and (review["human_review"] or review["independent_reviewer"]):
            reject("assistant self-review cannot claim human/independent review")
        expected_disposition = "accepted_correct" if review["manual_correct"] else "accepted_incorrect"
        if review.get("disposition") != expected_disposition:
            reject("disposition disagrees with verdict")
        if review.get("review_status") not in {"active", "revoked"}:
            reject("review status must be explicit active/revoked")
        pred, correct = grade(row["text"], item["gold"], item["answer_type"])
        if ("automatic_pred" not in review or "automatic_correct" not in review
                or type(review["automatic_correct"]) not in (bool, type(None))
                or review["automatic_pred"] != pred or review["automatic_correct"] != correct):
            reject("automatic grader snapshot drift")
        if review["review_status"] == "revoked":
            revoked += 1
        else:
            index[target] = review
    return index, dict(schema_version=SCHEMA, review_records=len(reviews),
                       active_review_records=len(index), revoked_review_records=revoked,
                       human_review_records=sum(r["human_review"] for r in index.values()),
                       independent_review_records=sum(r["independent_reviewer"] for r in index.values()))
