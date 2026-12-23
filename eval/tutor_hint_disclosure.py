"""Offline literal candidate spans, never a pedagogical or rubric verdict."""
from __future__ import annotations

from copy import deepcopy
import re

from eval.tutor_review_packet import validate_tutor_review_packet

SCHEMA = "tutor-hint-disclosure-v1"
MATCHING = "literal-case-sensitive-boundaries-v1"
_SYMBOLS = " +-−*/=<>≤≥≠≈^().√∞%"


def _supported(gold: str) -> bool:
    # Deliberately no LaTeX parser, equivalence engine or answer extraction.
    return (len(gold) <= 200 and any(c.isalnum() or c == "∞" for c in gold)
            and all(c.isalnum() or c in _SYMBOLS for c in gold))


def _word(char: str) -> bool:
    return char.isalnum() or char == "_"


def _spans(text: str, literal: str) -> list[tuple[int, int]]:
    spans = []
    for match in re.finditer("(?=" + re.escape(literal) + ")", text):
        start, end = match.start(), match.start() + len(literal)
        if start and _word(literal[0]) and _word(text[start - 1]):
            continue
        if end < len(text) and _word(literal[-1]) and _word(text[end]):
            continue
        # Do not take a digit fragment from signed/decimal/fraction numerals.
        if literal[0].isdigit() and start:
            if text[start - 1] in "+-−":
                continue
            if (start >= 2 and text[start - 1] in ".,/"
                    and text[start - 2].isdigit()):
                continue
        if (literal[-1].isdigit() and end + 1 < len(text)
                and text[end] in ".,/" and text[end + 1].isdigit()):
            continue
        spans.append((start, end))
    return spans


def triage_tutor_hint_disclosure(packet: dict, *, reference: dict | None = None) -> dict:
    """Validate all evidence first; return separate not_reviewed triage records.

    Offsets are zero-based Python Unicode code points, half-open, in the original
    response (not UTF-8 bytes). See the README for the intentionally narrow grammar.
    A clean scan is NOT evidence that a hint does not disclose an answer.
    """
    snapshot = deepcopy(packet)
    validate_tutor_review_packet(snapshot, reference=reference)
    records, findings = [], []
    for item in snapshot["items"]:
        payload = item["payload"]
        identity = {key: payload[key] for key in ("config", "id", "mode")}
        identity.update(payload_hash=item["payload_hash"],
                        packet_hash=snapshot["packet_hash"], review_status="not_reviewed")
        record = {**identity, "status": "out_of_scope", "reason": "full_mode",
                  "n_findings": 0}
        if payload["mode"] == "hint":
            gold = payload["gold_answer"].strip()
            if not gold:
                record.update(status="unknown", reason="missing_gold")
            elif not _supported(gold):
                record.update(status="unsupported", reason="unsupported_gold_literal")
            else:
                record.update(status="scanned", reason=None)
                present = bool(_spans(payload["question"], gold))
                response = payload["response"]
                for start, end in _spans(response, gold):
                    left, right = max(0, start - 40), min(len(response), end + 40)
                    findings.append({**identity, "span": [start, end],
                                     "matched_text": response[start:end],
                                     "excerpt_span": [left, right],
                                     "excerpt": response[left:right],
                                     "present_in_question": present})
                    record["n_findings"] += 1
        records.append(record)
    return {"schema": SCHEMA, "matching": MATCHING,
            "packet_hash": snapshot["packet_hash"], "review_status": "not_reviewed",
            "n_total": len(records),
            "n_hint": sum(r["mode"] == "hint" for r in records),
            "n_eligible": sum(r["status"] == "scanned" for r in records),
            "n_unscannable": sum(r["status"] in {"unknown", "unsupported"} for r in records),
            "n_out_of_scope": sum(r["status"] == "out_of_scope" for r in records),
            "n_with_candidates": sum(r["n_findings"] > 0 for r in records),
            "n_findings": len(findings), "records": records, "findings": findings}
