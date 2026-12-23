"""Evidence-bound preparation packets, deliberately separate from CacheEvalPair.

Hashes check integrity, not reviewer authenticity. Keep a trusted original packet.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

import pandas as pd

from eval.cache_eval import CacheEvalPair, _coerce_pair, _unique_json_object

LABELS = {"paraphrase", "number_changed"}
IMMUTABLE = ("pair_id", "base_id", "base_question", "query_question",
             "proposed_label", "source", "split", "provenance")
REVIEW = ("review_status", "confirmed_label", "reviewer", "comment")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _text(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")


def _content(case: Mapping[str, Any]) -> dict[str, Any]:
    return {key: case[key] for key in IMMUTABLE}


def build_pair_packet(rows: Sequence[Mapping[str, Any]] | pd.DataFrame) -> dict[str, Any]:
    """Copy source records without text/ID normalization; never infer review."""
    records = rows.to_dict("records") if isinstance(rows, pd.DataFrame) else rows
    cases = []
    for row in records:
        if not isinstance(row, Mapping) or set(row) - set(IMMUTABLE):
            raise ValueError("Unexpected source fields")
        if set(IMMUTABLE) - {"source", "split"} - set(row):
            raise ValueError("Missing source fields")
        case = deepcopy({key: row.get(key) for key in IMMUTABLE})
        case.update(content_hash=_hash(case), review_status="not_reviewed",
                    confirmed_label=None, reviewer="", comment="")
        cases.append(case)
    packet = {"schema_version": 1, "cases": cases}
    packet["packet_hash"] = _hash([_content(case) for case in cases])
    validate_pair_packet(packet)
    return packet


def validate_pair_packet(packet: dict[str, Any]) -> dict[str, int]:
    """Reject malformed identity, stale hashes and unbound review decisions."""
    if not isinstance(packet, dict) or set(packet) != {"schema_version", "cases", "packet_hash"}:
        raise ValueError("Unexpected packet fields")
    if type(packet["schema_version"]) is not int or packet["schema_version"] != 1:
        raise ValueError("Unsupported schema_version")
    if not isinstance(packet["cases"], list) or not packet["cases"]:
        raise ValueError("cases must be a nonempty list")
    seen = set()
    bases = {}
    reviewed = 0
    for case in packet["cases"]:
        if not isinstance(case, dict) or set(case) != set(IMMUTABLE + REVIEW + ("content_hash",)):
            raise ValueError("Unexpected case fields")
        for field in ("pair_id", "base_id", "base_question", "query_question"):
            _text(case[field], field)
        if case["pair_id"] in seen:
            raise ValueError("Duplicate pair_id")
        seen.add(case["pair_id"])
        for field in ("source", "split"):
            if case[field] is not None:
                _text(case[field], field)
        if not isinstance(case["provenance"], dict) or not case["provenance"]:
            raise ValueError("provenance must be a nonempty JSON object")
        # Serialization is also a strict JSON/finite-value check.
        digest = _hash(_content(case))
        if case["content_hash"] != digest:
            raise ValueError("Content hash mismatch")
        identity = (case["base_question"], case["split"], case["source"])
        if case["base_id"] in bases and bases[case["base_id"]] != identity:
            raise ValueError("Inconsistent base_id content/source/split")
        bases[case["base_id"]] = identity
        if not isinstance(case["proposed_label"], str) or case["proposed_label"] not in LABELS:
            raise ValueError("Invalid proposed_label")
        status = case["review_status"]
        if not isinstance(status, str) or status not in {"not_reviewed", "confirmed", "rejected"}:
            raise ValueError("Invalid review_status")
        if not all(isinstance(case[key], str) for key in ("reviewer", "comment")):
            raise ValueError("reviewer/comment must be strings")
        if status == "confirmed":
            if not isinstance(case["confirmed_label"], str) or case["confirmed_label"] not in LABELS:
                raise ValueError("Confirmed review requires confirmed_label")
        elif case["confirmed_label"] is not None:
            raise ValueError("Unconfirmed review cannot carry confirmed_label")
        if status != "not_reviewed":
            _text(case["reviewer"], "reviewer")
            _text(case["comment"], "comment/evidence")
            reviewed += 1
    if packet["packet_hash"] != _hash([_content(case) for case in packet["cases"]]):
        raise ValueError("Packet hash mismatch")
    return {"rows": len(seen), "reviewed_rows": reviewed}


def validate_pair_reviews(reference: dict[str, Any], edited: dict[str, Any]) -> dict[str, int]:
    """Only review fields may change relative to the trusted reference."""
    validate_pair_packet(reference)
    counts = validate_pair_packet(edited)
    original = {case["pair_id"]: _content(case) for case in reference["cases"]}
    current = {case["pair_id"]: _content(case) for case in edited["cases"]}
    if _json(original) != _json(current):
        raise ValueError("Review does not match trusted pair content/identity")
    return counts


def export_pair_packet(packet: dict[str, Any], path: str | Path) -> Path:
    """Write a new JSON artifact; never overwrite an existing packet."""
    validate_pair_packet(packet)
    path = Path(path)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(_json(packet) + "\n")
    return path


def load_pair_packet(path: str | Path) -> dict[str, Any]:
    def reject(value: str) -> Any:
        raise ValueError(f"Non-finite JSON constant: {value}")
    packet = json.loads(Path(path).read_text(encoding="utf-8"),
                        object_pairs_hook=_unique_json_object, parse_constant=reject)
    validate_pair_packet(packet)
    return packet


def to_cache_eval_pairs(
    reference: dict[str, Any], reviewed: dict[str, Any],
    embeddings: Mapping[str, Mapping[str, Any]],
) -> list[CacheEvalPair]:
    """Fail closed unless every pair is confirmed; bind vectors by ID + hash.

    Returns evaluator-only fields. Caller retains packets as the provenance sidecar.
    """
    validate_pair_reviews(reference, reviewed)
    if any(case["review_status"] != "confirmed" for case in reviewed["cases"]):
        raise ValueError("All exported pairs must be confirmed")
    if set(embeddings) != {case["pair_id"] for case in reviewed["cases"]}:
        raise ValueError("Embedding pair IDs must match packet exactly")
    result = []
    for case in reviewed["cases"]:
        entry = embeddings[case["pair_id"]]
        if set(entry) != {"content_hash", "base_embedding", "query_embedding"}:
            raise ValueError("Unexpected embedding fields")
        if entry["content_hash"] != case["content_hash"]:
            raise ValueError("Embedding content hash mismatch")
        pair = _coerce_pair({"base_question": case["base_question"],
                             "query_question": case["query_question"],
                             "is_paraphrase": case["confirmed_label"] == "paraphrase",
                             "base_embedding": entry["base_embedding"],
                             "query_embedding": entry["query_embedding"]})
        if result and pair.base_embedding.shape != result[0].base_embedding.shape:
            raise ValueError("Embedding dim mismatch across pairs")
        result.append(pair)
    return result
