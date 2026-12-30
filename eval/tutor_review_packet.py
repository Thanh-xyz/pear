"""Offline Tutor evidence packets; ratings are separate from sealed content.

Keep an untouched packet outside the reviewer's editable workspace. Digests detect
accidental changes, not authenticity: validate returned evidence against that copy.
No model calls, score parsing, positional joins, or automatic human review.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from eval.chain_eval import (
    RUBRIC_CRITERIA, TUTOR_MODES, TUTOR_RUBRIC,
    compute_judge_agreement, export_tutor_scoring_sheet,
)

SCHEMA = "tutor-review-packet-v1"
PAYLOAD_FIELDS = {"id", "config", "mode", "question", "response", "gold_answer",
                  "rubric_version", "rubric"}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _text(value: Any, field: str, *, blank: bool = False) -> None:
    if not isinstance(value, str) or (not blank and not value.strip()):
        raise ValueError(f"{field} must be a {'possibly empty' if blank else 'non-empty'} string")


def _key(payload: dict) -> tuple[str, str, str]:
    return payload["config"], payload["id"], payload["mode"]


def _sealed(packet: dict) -> dict:
    return {"schema": packet["schema"], "items": [
        {"payload": item["payload"], "payload_hash": item["payload_hash"]}
        for item in packet["items"]]}


def build_tutor_review_packet(samples, *, rubric_version: str) -> dict:
    """Require explicit config/mode and literal string IDs/content, never infer them."""
    _text(rubric_version, "rubric_version")
    items = []
    for sample in samples:
        payload = {field: sample.get(field) for field in
                   ("id", "config", "mode", "question", "response")}
        payload.update(gold_answer=sample.get("gold_answer", ""),
                       rubric_version=rubric_version,
                       rubric=json.loads(_json(TUTOR_RUBRIC)))
        items.append({"payload": payload, "payload_hash": _hash(payload),
                      "review_status": "not_reviewed"})
    packet = {"schema": SCHEMA, "items": items}
    packet["packet_hash"] = _hash(_sealed(packet))
    validate_tutor_review_packet(packet)
    return packet


def validate_tutor_review_packet(packet: dict, *, reference: dict | None = None) -> dict:
    """Validate hashes and exact schema; optionally pin to a trusted original copy."""
    try:
        if set(packet) != {"schema", "items", "packet_hash"} or packet["schema"] != SCHEMA:
            raise ValueError("Invalid packet schema")
        if not isinstance(packet["items"], list):
            raise ValueError("items must be a list")
        seen = set()
        for item in packet["items"]:
            if set(item) != {"payload", "payload_hash", "review_status"}:
                raise ValueError("Invalid item schema; ratings belong outside packet")
            payload = item["payload"]
            if set(payload) != PAYLOAD_FIELDS:
                raise ValueError("Invalid payload schema")
            for field in PAYLOAD_FIELDS - {"rubric"}:
                _text(payload[field], field, blank=field == "gold_answer")
            if payload["mode"] not in TUTOR_MODES:
                raise ValueError("Invalid Tutor mode")
            if _json(payload["rubric"]) != _json(TUTOR_RUBRIC):
                raise ValueError("Unsupported rubric definition")
            if item["review_status"] != "not_reviewed":
                raise ValueError("Packet status stays not_reviewed; submit ratings separately")
            if item["payload_hash"] != _hash(payload):
                raise ValueError("Payload hash mismatch")
            key = _key(payload)
            if key in seen:
                raise ValueError("Duplicate config/id/mode")
            seen.add(key)
        if packet["packet_hash"] != _hash(_sealed(packet)):
            raise ValueError("Packet hash mismatch")
        if reference is not None:
            validate_tutor_review_packet(reference)
            if _json(_sealed(packet)) != _json(_sealed(reference)):
                raise ValueError("Evidence differs from trusted reference")
        return {"n_rows": len(seen), "n_reviewed": 0, "n_not_reviewed": len(seen)}
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Malformed Tutor packet") from exc


def export_tutor_review_packet(packet: dict, path: str | Path) -> Path:
    """Exclusive-create a UTF-8 JSON evidence file; never overwrite evidence."""
    validate_tutor_review_packet(packet)
    path = Path(path)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(_json(packet) + "\n")
    return path


def parse_review_json(data: bytes) -> Any:
    """Reject ambiguous/non-finite JSON recursively before validating evidence."""
    def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate object key")
            result[key] = value
        return result

    def constant(_token: str) -> Any:
        raise ValueError("non-finite number")

    def finite_float(token: str) -> float:
        value = float(token)
        if not math.isfinite(value):
            raise ValueError("non-finite number")
        return value

    return json.loads(data.decode('utf-8'), object_pairs_hook=object_pairs,
                      parse_constant=constant, parse_float=finite_float)


def load_tutor_review_packet(path: str | Path) -> dict:
    packet = parse_review_json(Path(path).read_bytes())
    validate_tutor_review_packet(packet)
    return packet


def export_packet_scoring_sheet(packet: dict, path: str | Path, *, config: str) -> Path:
    """Reuse existing blank-sheet exporter; sheet is a convenience, NOT evidence.

    Returned ratings must explicitly carry config/id/mode/payload_hash from the
    evidence packet. A spreadsheet alone cannot establish content provenance.
    """
    validate_tutor_review_packet(packet)
    samples = [deepcopy(item["payload"]) for item in packet["items"]
               if item["payload"]["config"] == config]
    if not samples:
        raise ValueError("No packet items for config")
    path = Path(path)
    with TemporaryDirectory() as directory:
        temporary = Path(directory) / ("sheet" + path.suffix)
        export_tutor_scoring_sheet(samples, temporary)
        content = temporary.read_text(encoding="utf-8")
    with path.open("x", encoding="utf-8", newline="") as stream:
        stream.write(content)
    return path


def agreement_records(packet: dict, ratings, *, config: str, reviewer_kind: str) -> list[dict]:
    """Bind complete ratings to evidence; delegate score validation to existing API.

    reviewer_kind is an explicit caller assertion, not proof of human authorship.
    Fixture ratings remain fixture and cannot enter the human side of the wrapper.
    """
    validate_tutor_review_packet(packet)
    if reviewer_kind not in {"human", "judge", "fixture"}:
        raise ValueError("Invalid reviewer_kind")
    expected = {_key(i["payload"]): i for i in packet["items"]
                if i["payload"]["config"] == config}
    if not expected:
        raise ValueError("No packet items for config")
    seen, records = set(), []
    for rating in ratings:
        if not isinstance(rating, dict):
            raise ValueError("Rating must be a mapping")
        for field in ("config", "id", "mode"):
            _text(rating.get(field), field)
        key = _key(rating)
        if key not in expected or key in seen:
            raise ValueError("Unknown or duplicate rating identity")
        if rating.get("payload_hash") != expected[key]["payload_hash"]:
            raise ValueError("Rating payload hash mismatch")
        if rating.get("reviewer_kind") != reviewer_kind or rating.get("review_status") != "reviewed":
            raise ValueError("Explicit matching reviewer_kind and reviewed status required")
        _text(rating.get("reviewer"), "reviewer")
        scores = rating.get("scores")
        if not isinstance(scores, dict) or set(scores) != set(RUBRIC_CRITERIA):
            raise ValueError("Complete rubric scores required")
        records.append({"id": key[1], "mode": key[2], **deepcopy(scores)})
        seen.add(key)
    if seen != expected.keys():
        raise ValueError("Missing packet ratings")
    return records


def compute_packet_agreement(packet: dict, human_ratings, judge_ratings, *, config: str) -> dict:
    """Existing identity pairing/scoring is the sole agreement implementation."""
    human = agreement_records(packet, human_ratings, config=config, reviewer_kind="human")
    judge = agreement_records(packet, judge_ratings, config=config, reviewer_kind="judge")
    return compute_judge_agreement(human, judge)
