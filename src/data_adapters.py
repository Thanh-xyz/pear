"""Read-only pandas normalization of pinned raw snapshots, before content QA.

Every raw row is retained. ``eligible`` means structurally usable for later QA;
no row has been reviewed, corrected, sampled, deduplicated or split here.
"""
from __future__ import annotations

import ast
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import unicodedata
from collections.abc import Mapping

import pandas as pd

from src.answer_extract import last_boxed, parse_number
from src.data_sources import ROOT, SHA, SnapshotError, read_snapshot_frame, verify_snapshot

HASH_FIELDS = ["id", "source", "source_revision", "question", "gold", "explanation", "choices", "answer_type"]
FINDING_COLUMNS = ["id", "source", "content_sha256", "reason_code", "severity", "original_split", "source_config", "source_revision"]
CHOICE = re.compile(r"^\s*([A-Da-d])\s*[.):,]\s*(.*?)\s*$", re.S)
GOLD_CHOICE = re.compile(r"^\s*([A-Da-d])(?:\s*[.):,](?:\s*.*)?)?\s*$", re.S)
VNH_CHOICE = re.compile(r"(?m)^[ \t\xa0]*([A-D])[.)][ \t\xa0]*")
FIGURE = re.compile(r"hình\s*vẽ|như\s*hình|hình\s*bên|hình\s+(?:dưới|sau)(?:\s+đây)?\b|đồ\s*thị\s*(?:như|ở)\s*hình|\[asy\]|(?:shown|given)\s+in\s+(?:the\s+)?(?:figure|diagram)", re.I)
STEM_LABEL = re.compile(r"(?:^|\n|\^)\s*[A-D]\s*[.)]")
# GSM8K solution annotations are response traces, not question content.
SOLUTION_TRACE = re.compile(r"<<[^<>\n]*=[^<>\n]*>>|####\s*[-+]?\d")
SOLUTION_PROSE = re.compile(
    r"\?[\s\S]*?\n[ \t]*\n[ \t]*(?:Để tính|Lời giải|Đáp án|Đầu tiên|Ta có|Vậy[, ]|Bước\s*1|Giả\s+sử[^\n]*(?:vậy|suy\s*ra))"
    r"|[?.]\s*\n[ \t]*\n[ \t]*Số\s+chân[^\n]*là:\s*\d+\s*[x×*]\s*\d+\s*="
    r"|^(?:Sẽ\s+sử\s+dụng\s+tổng\s+số|Câu\s+hỏi\s+yêu\s+cầu\s+tính)[\s\S]*?(?:Vì\s+vậy|Vậy|Do\s+đó)[\s\S]*?=",
    re.I,
)


def canonical_value(value):
    """Convert native/pandas missing scalars to JSON null, keeping text untouched."""
    if isinstance(value, Mapping):
        return {str(key): canonical_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [canonical_value(item) for item in value]
    if hasattr(value, "tolist") and not isinstance(value, (str, bytes)):
        return canonical_value(value.tolist())
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        return canonical_value(value.item())
    return value


def content_hash(row: Mapping) -> str:
    """Stable before-QA hash; statuses/reasons/provenance pointers are excluded."""
    payload = {field: canonical_value(row.get(field)) for field in HASH_FIELDS}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode("utf-8")).hexdigest()


def _text(value) -> str:
    value = canonical_value(value)
    if value is None:
        return ""
    return unicodedata.normalize("NFC", value if isinstance(value, str) else str(value)).strip()


def _native_text(value):
    """Retain the original field for audit; canonicalize missing values only."""
    return canonical_value(value)


def _native_choices(value) -> tuple[list[dict], list[str], list]:
    reasons = []
    value = canonical_value(value)
    if isinstance(value, str):
        try:
            value = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return [{"label": "", "text": _text(value)}], ["choices_parse_error"], [value]
    if not isinstance(value, (list, tuple)):
        return [], ["choices_parse_error"], [] if value is None else [value]
    choices = []
    for item in value:
        text = _text(item)
        match = CHOICE.fullmatch(text)
        if not isinstance(item, str) or not match:
            choices.append({"label": "", "text": text})
            reasons.append("choice_label_invalid")
        else:
            choices.append({"label": match[1].upper(), "text": match[2]})
    return choices, reasons, list(value)


def _embedded_choices(question: str) -> tuple[str, list[dict]]:
    """Only parse option labels anchored at the start of a source line."""
    matches = list(VNH_CHOICE.finditer(question))
    if not matches:
        return question, []
    choices = []
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(question)
        choices.append({"label": match[1], "text": question[match.end():end].strip()})
    return question[:matches[0].start()].strip(), choices


def has_nonunique_gold_choice(choices: list[dict], gold: str) -> bool:
    """Detect repeated gold text, without equating numbers, units or formulas."""
    matches = [item for item in choices if item["label"] == gold]
    if len(matches) != 1:
        return False  # Invalid/missing labels have separate structural blockers.
    key = lambda text: re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()
    target = key(matches[0]["text"])
    return bool(target) and any(
        item["label"] != gold and key(item["text"]) == target for item in choices
    )


def _validate_choices(choices: list[dict], gold: str) -> list[str]:
    reasons = []
    labels = [item["label"] for item in choices]
    valid = [label for label in labels if label in "ABCD" and len(label) == 1]
    if len(choices) < 2 or len(choices) > 4:
        reasons.append("choice_count_invalid")
    if len(valid) != len(labels):
        reasons.append("choice_label_invalid")
    if any(count > 1 for label, count in Counter(valid).items()):
        reasons.append("duplicate_choice_labels")
    if any(not item["text"] for item in choices):
        reasons.append("choice_text_empty")
    if gold not in valid:
        reasons.append("gold_choice_missing")
    if has_nonunique_gold_choice(choices, gold):
        reasons.append("gold_choice_text_nonunique")
    return reasons



# A source gold is a whole numeric literal, unlike model-response extraction.
# A single separator may be decimal or thousands according to source locale;
# validation preserves the literal rather than deciding its mathematical value.
_NUMERIC_ATOM = re.compile(r"(?:\d+|\d+[.,]\d+|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?)")


def validate_number_gold(value) -> bool:
    """Accept a complete finite numeric source token, preserving locale text.

    Supports an optional sign and fraction with unsigned numeric denominator.
    Text containing a number, malformed separators and zero division fail; this
    does not interpret ambiguous locale separators or certify a numeric answer.
    """
    if not isinstance(value, str) or not value.strip():
        return False
    token = value.strip()
    if token[:1] in {"+", "-"}:
        token = token[1:]
    parts = token.split("/")
    if len(parts) not in {1, 2} or any(_NUMERIC_ATOM.fullmatch(part.strip()) is None for part in parts):
        return False
    number = parse_number(value)
    return number is not None and math.isfinite(number)


def normalize_row(source: str, raw: Mapping, *, manifest_sha256: str, source_files: list[dict] | None = None) -> dict:
    """Normalize one row with source locators; retain uncertain rows in quarantine."""
    if source not in {"vimathqa", "vigsm8k", "vnhsge", "math_vi"}:
        raise SnapshotError("Unsupported adapter source")
    original_split = str(raw["_original_split"])
    source_config = str(raw["_source_config"])
    row_index = int(raw["_raw_row_index"])
    raw_id = _text(raw["_raw_id"])
    revision = str(raw["_source_revision"])
    if not SHA.fullmatch(revision) or not raw_id or row_index < 0:
        raise SnapshotError("Invalid source row provenance")
    reasons = []
    choices, choices_raw = [], []
    language, answer_type, level = "vi", "mcq", None
    if source == "math_vi":
        native_question, solution_raw = raw.get("problem"), _native_text(raw.get("solution"))
        question = _text(native_question)
        explanation = _text(solution_raw) or None
        native_gold = last_boxed(solution_raw) if isinstance(solution_raw, str) else None
        gold = _text(native_gold)
        language, answer_type = "en", "expr"
        level_match = re.fullmatch(r"Level\s+([1-5])", _text(raw.get("level")))
        level = int(level_match[1]) if level_match else None
        if level is None:
            reasons.append("math_level_invalid")
        if not gold:
            reasons.append("boxed_gold_missing")
        reasons.append("deferred_translation")
        stable_id = f"math-{source_config}-{row_index}"
    elif source == "vigsm8k":
        native_question, native_gold = raw.get("question"), raw.get("answer")
        question, gold = _text(native_question), _text(native_gold)
        explanation = _text(raw.get("explanation")) or None
        answer_type = "number"
        if SOLUTION_TRACE.search(question):
            reasons.append("solution_trace_in_question")
        if SOLUTION_PROSE.search(question) and re.search(r"\d+\s*[x×*+/:=-]\s*\d+", question):
            reasons.append("solution_prose_in_question")
        if not validate_number_gold(gold):
            reasons.append("numeric_gold_invalid")
        stable_id = f"vigsm8k-{original_split}-{raw_id}"
    elif source == "vimathqa":
        native_question, native_gold = raw.get("question"), raw.get("right_choice")
        stem = _text(native_question)
        choices, choice_reasons, choices_raw = _native_choices(raw.get("choices"))
        reasons.extend(choice_reasons)
        match = GOLD_CHOICE.fullmatch(_text(native_gold))
        gold = match[1].upper() if match else _text(native_gold)
        if not match:
            reasons.append("gold_label_invalid")
        reasons.extend(_validate_choices(choices, gold))
        if STEM_LABEL.search(stem):
            reasons.append("choice_label_in_question")
        # Keep choice order and text: do not sort, omit malformed choices or infer labels.
        rendered = [f"{item['label']}. {item['text']}" if item["label"] else item["text"] for item in choices]
        question = stem + ("\n" + "\n".join(rendered) if rendered else "")
        explanation = _text(raw.get("answer")) or None
        stable_id = f"vimathqa-{original_split}-{row_index}"
    else:
        native_question, native_gold = raw.get("question"), raw.get("choice")
        # Removing an explicit source item number preserves all mathematical text.
        question = re.sub(r"^\s*Câu\s*\d+\s*[).:]\s*", "", _text(native_question))
        stem, choices = _embedded_choices(question)
        choices_raw = [dict(item) for item in choices]
        match = GOLD_CHOICE.fullmatch(_text(native_gold))
        gold = match[1].upper() if match else _text(native_gold)
        if not match:
            reasons.append("gold_label_invalid")
        reasons.extend(_validate_choices(choices, gold))
        if canonical_value(raw.get("image_question")) is not None:
            reasons.append("question_image_dependency")
        explanation = _text(raw.get("explanation")) or None
        stable_id = f"vnhsge-{raw_id}"
    if not isinstance(native_question, str) or not _text(native_question):
        reasons.append("question_missing_or_invalid")
    if FIGURE.search(question):
        reasons.append("figure_reference")
    if not gold:
        reasons.append("gold_missing")
    reasons = list(dict.fromkeys(reasons))
    blocking = [reason for reason in reasons if reason != "deferred_translation"]
    status = "quarantine" if blocking else ("deferred" if source == "math_vi" else "eligible")
    row = {"id": stable_id, "source": source, "question": question, "answer_type": answer_type,
           "gold": gold, "explanation": explanation, "choices": choices, "level": level,
           "language": language, "raw_id": raw_id, "original_split": original_split,
           "source_config": source_config, "source_revision": revision, "raw_row_index": row_index,
           "manifest_sha256": manifest_sha256, "source_files": source_files or [],
           "question_raw": _native_text(native_question), "gold_raw": _native_text(native_gold),
           "choices_raw": choices_raw, "level_raw": _native_text(raw.get("level")),
           "explanation_raw": _native_text(raw.get("solution") if source == "math_vi" else raw.get("answer") if source == "vimathqa" else raw.get("explanation")),
           "status": status, "reason_codes": reasons, "review_status": "not_reviewed"}
    row["content_sha256"] = content_hash(row)
    return row


def normalize_snapshots(cfg: dict, raw_root: str | Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read all configured pinned partitions without modifying snapshots or dataset."""
    base = Path(raw_root or cfg.get("snapshots", {}).get("root", "data/raw"))
    if not base.is_absolute():
        base = ROOT / base
    rows, findings = [], []
    for source, source_cfg in cfg["sources"].items():
        revision = source_cfg.get("revision", "")
        if not isinstance(revision, str) or not SHA.fullmatch(revision):
            raise SnapshotError("Normalization requires configured immutable revisions")
        snapshot = base / source / revision
        integrity = verify_snapshot(snapshot, source=source, cfg=source_cfg)
        if integrity["status"] != "PASS":
            raise SnapshotError("Normalization stopped at invalid source snapshot")
        manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
        files = {item["path"]: item for item in manifest["files"]}
        for part in manifest["partitions"]:
            raw_frame = read_snapshot_frame(snapshot, part["config"], part["split"], verify=False)
            pointers = [{"path": name, "sha256": files[name]["sha256"]} for name in part["files"]]
            for raw in raw_frame.to_dict(orient="records"):
                row = normalize_row(source, raw, manifest_sha256=integrity["manifest_sha256"], source_files=pointers)
                rows.append(row)
                for reason in row["reason_codes"]:
                    findings.append({"id": row["id"], "source": source, "content_sha256": row["content_sha256"],
                                     "reason_code": reason, "severity": "INFO" if reason == "deferred_translation" else "ERROR",
                                     "original_split": part["split"], "source_config": part["config"], "source_revision": revision})
    staging = pd.DataFrame(rows)
    if not staging.empty:
        for name in ["id", "gold", "raw_id"]:
            staging[name] = staging[name].astype("string")
        if staging["id"].duplicated().any():
            raise SnapshotError("Stable source IDs are not unique; normalization stopped")
    return staging, pd.DataFrame(findings, columns=FINDING_COLUMNS)
