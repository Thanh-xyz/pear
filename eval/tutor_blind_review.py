"""Offline blind-review envelope around, not a revision of, packet-v1.

Only distribute the sheet. Keep packet and mapping in the coordinator workspace.
Hashes detect corruption, not authorship; retain a trusted mapping as well.
"""
from copy import deepcopy
from pathlib import Path
import random
from uuid import UUID

from eval.chain_eval import RUBRIC_CRITERIA, _validate_rubric_score
from eval.tutor_review_packet import (
    _hash, _json, agreement_records, validate_tutor_review_packet,
)

SCHEMA = "tutor-blind-mapping-v1"
SHEET_FIELDS = {"review_id", "question", "response", "mode", "rubric_version",
                "rubric", "scores", "review_status", "reviewer_kind", "reviewer"}


def build_blind_review(packet: dict, *, seed: int) -> tuple[list[dict], dict]:
    """Return a blank reviewer sheet and a separate private, reproducible mapping.

    IDs are opaque random UUIDs, unrelated to original IDs/configs. Seed is private
    reproducibility metadata, not a security secret or a promise of anonymity.
    """
    validate_tutor_review_packet(packet)
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    rng = random.Random(seed)
    items = list(packet["items"])
    rng.shuffle(items)
    sheet, entries = [], []
    used = set()
    for item in items:
        review_id = str(UUID(int=rng.getrandbits(128), version=4))
        while review_id in used:
            review_id = str(UUID(int=rng.getrandbits(128), version=4))
        used.add(review_id)
        payload = item["payload"]
        entries.append({"review_id": review_id, "packet_hash": packet["packet_hash"],
                        **{k: payload[k] for k in ("config", "id", "mode")},
                        "payload_hash": item["payload_hash"]})
        sheet.append({"review_id": review_id,
                      **{k: deepcopy(payload[k]) for k in
                         ("question", "response", "mode", "rubric_version", "rubric")},
                      "scores": dict.fromkeys(RUBRIC_CRITERIA),
                      "review_status": "not_reviewed", "reviewer_kind": None,
                      "reviewer": None})
    mapping = {"schema": SCHEMA, "seed": seed,
               "packet_hash": packet["packet_hash"], "entries": entries}
    mapping["mapping_hash"] = _hash(mapping)
    return sheet, mapping


def validate_blind_mapping(packet: dict, mapping: dict, *, reference: dict | None = None) -> dict:
    """Reconstruct all bindings from the trusted packet, including seeded IDs.

    A trusted reference additionally pins the export itself. A digest alone cannot
    authenticate a fully regenerated export or protect a replaced trusted copy.
    """
    try:
        _, expected = build_blind_review(packet, seed=mapping["seed"])
        if _json(mapping) != _json(expected):
            raise ValueError("Blind mapping differs from packet/seed bindings or hash")
        if reference is not None and _json(mapping) != _json(reference):
            raise ValueError("Blind mapping differs from trusted reference")
        return {"n_rows": len(expected["entries"])}
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Malformed blind mapping") from exc


def import_blind_ratings(packet: dict, mapping: dict, returned_sheet, *,
                         reviewer_kind: str, reference_mapping: dict | None = None) -> list[dict]:
    """Join a complete returned sheet by review_id, never position.

    Each row must explicitly assert reviewed status, reviewer and matching kind.
    Return packet-bound ratings consumable by agreement_records per config.
    """
    validate_blind_mapping(packet, mapping, reference=reference_mapping)
    if reviewer_kind not in {"human", "judge", "fixture"}:
        raise ValueError("Invalid reviewer_kind")
    blank, _ = build_blind_review(packet, seed=mapping["seed"])
    expected = {row["review_id"]: row for row in blank}
    bindings = {row["review_id"]: row for row in mapping["entries"]}
    seen, ratings = set(), []
    for row in returned_sheet:
        if not isinstance(row, dict) or set(row) != SHEET_FIELDS:
            raise ValueError("Invalid reviewer sheet schema")
        rid = row["review_id"]
        if not isinstance(rid, str) or rid not in expected or rid in seen:
            raise ValueError("Unknown or duplicate review_id")
        for field in ("question", "response", "mode", "rubric_version", "rubric"):
            if _json(row[field]) != _json(expected[rid][field]):
                raise ValueError("Reviewer sheet content differs from packet")
        if row["review_status"] != "reviewed" or row["reviewer_kind"] != reviewer_kind:
            raise ValueError("Explicit reviewed status and matching reviewer_kind required")
        scores = row["scores"]
        if not isinstance(scores, dict) or set(scores) != set(RUBRIC_CRITERIA):
            raise ValueError("Complete rubric scores required")
        for criterion, value in scores.items():
            _validate_rubric_score(value, criterion)
        binding = bindings[rid]
        ratings.append({**{k: binding[k] for k in ("config", "id", "mode", "payload_hash")},
                        **{k: deepcopy(row[k]) for k in
                           ("scores", "review_status", "reviewer_kind", "reviewer")}})
        seen.add(rid)
    if seen != expected.keys():
        raise ValueError("Missing review_id")
    for config in {row["config"] for row in ratings}:
        agreement_records(packet, [r for r in ratings if r["config"] == config],
                          config=config, reviewer_kind=reviewer_kind)
    return ratings


def export_blind_sheet(packet: dict, mapping: dict, path: str | Path) -> Path:
    """Exclusive-create only the public blank sheet (JSON array, UTF-8)."""
    validate_blind_mapping(packet, mapping)
    sheet, _ = build_blind_review(packet, seed=mapping["seed"])
    return _export_json(sheet, path)


def export_blind_mapping(packet: dict, mapping: dict, path: str | Path) -> Path:
    """Exclusive-create private mapping; never give this file to reviewers."""
    validate_blind_mapping(packet, mapping)
    return _export_json(mapping, path)


def _export_json(value, path) -> Path:
    path = Path(path)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(_json(value) + "\n")
    return path
