"""Pinned translation batches, conservative checks and hash-bound acceptance.

No network, credentials or client import. Notebook and CLI share this module.
Passing mechanical checks never counts as semantic translation review.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

import pandas as pd

from src.data_adapters import canonical_value, content_hash
from src.prompts import TRANSLATE_SYSTEM


class TranslationError(ValueError):
    pass


def digest(value):
    return sha256(json.dumps(canonical_value(value), ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def read_records(path):
    path = Path(path)
    if not path.exists():
        return []
    try:
        rows = [json.loads(line, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
                for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (ValueError, OSError) as exc:
        raise TranslationError("Malformed translation/review JSONL; repair explicitly before resume") from exc
    if any(not isinstance(row, dict) for row in rows):
        raise TranslationError("Translation/review rows must be objects")
    return rows


def choose_batch(items, limit, seed=42):
    if not isinstance(limit, int) or isinstance(limit, bool) or not 0 < limit <= len(items):
        raise TranslationError("Batch size must be positive and no larger than the source pool")
    if len({row["id"] for row in items}) != len(items):
        raise TranslationError("Duplicate source ID")
    remaining = list(items)
    levels, subjects, selected = Counter(), Counter(), []
    while len(selected) < limit:
        row = min(remaining, key=lambda r: (levels[r["level"]], subjects[r["source_config"]], digest([seed, r["id"]])))
        selected.append(deepcopy(row))
        remaining.remove(row)
        levels[row["level"]] += 1
        subjects[row["source_config"]] += 1
    return selected


def create_batch(items, limit, model_spec, seed=42):
    batch = {"contract_version": "math-translation-v1", "seed": seed,
             "source_pool_sha256": digest(sorted((r["id"], r["source_content_sha256"]) for r in items)),
             "prompt_sha256": sha256(TRANSLATE_SYSTEM.encode()).hexdigest(),
             "model_spec": deepcopy(model_spec), "model_spec_sha256": digest(model_spec),
             "items": choose_batch(items, limit, seed)}
    batch["batch_sha256"] = digest(batch)
    return batch


def validate_batch(batch):
    if batch.get("contract_version") != "math-translation-v1" or batch.get("batch_sha256") != digest({k: v for k, v in batch.items() if k != "batch_sha256"}):
        raise TranslationError("Batch manifest hash/version mismatch")
    if batch.get("prompt_sha256") != sha256(TRANSLATE_SYSTEM.encode()).hexdigest() or batch.get("model_spec_sha256") != digest(batch.get("model_spec")):
        raise TranslationError("Batch prompt/model hash mismatch")
    items = batch.get("items", [])
    if not items or len({r["id"] for r in items}) != len(items):
        raise TranslationError("Empty batch or duplicate ID")
    return batch


def load_batch(path):
    try:
        return validate_batch(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise TranslationError("Invalid batch manifest") from exc


MATH_SPAN = re.compile(r"\$\$[\s\S]*?\$\$|(?<!\\)\$(?:\\.|[^$])*?(?<!\\)\$|\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\]")


def quality_flags(problem_en, question):
    flags = []
    if not isinstance(question, str) or not question.strip():
        return ["empty_translation"]
    if Counter(MATH_SPAN.findall(problem_en)) != Counter(MATH_SPAN.findall(question)):
        flags.append("math_markup_changed")
    if Counter(re.findall(r"\d+(?:[.,]\d+)?", problem_en)) != Counter(re.findall(r"\d+(?:[.,]\d+)?", question)):
        flags.append("numeric_literals_changed")
    if question.strip() == problem_en.strip():
        flags.append("source_unchanged")
    return flags


def make_translation(item, response, batch):
    validate_batch(batch)
    question = response.get("text", "").strip()
    row = {**deepcopy(item), "question": question, "response": deepcopy(response),
           "batch_sha256": batch["batch_sha256"], "prompt_sha256": batch["prompt_sha256"],
           "model_spec_sha256": batch["model_spec_sha256"], "review_status": "not_reviewed",
           "quality_flags": quality_flags(item["problem_en"], question)}
    if response.get("error"):
        row["quality_flags"].append("model_error")
    if response.get("finish_reason") not in {None, "STOP", "stop"}:
        row["quality_flags"].append("incomplete_response")
    row["translation_sha256"] = digest(row)
    return row


def validate_records(batch, records):
    validate_batch(batch)
    source = {r["id"]: r for r in batch["items"]}
    latest = {}
    for row in records:
        item = source.get(row.get("id"))
        if item is None or row.get("translation_sha256") != digest({k: v for k, v in row.items() if k != "translation_sha256"}):
            raise TranslationError("Unknown ID or translation hash mismatch")
        if any(row.get(k) != v for k, v in item.items()) or any(row.get(k) != batch[k] for k in ("batch_sha256", "prompt_sha256", "model_spec_sha256")):
            raise TranslationError("Stale source, prompt or model provenance")
        if row.get("response", {}).get("model") != batch["model_spec"]["model"]:
            raise TranslationError("Response model differs from batch model")
        rebuilt = make_translation(item, row["response"], batch)
        if rebuilt != row:
            raise TranslationError("Translation text/flags differ from raw response")
        if row["id"] in latest and not latest[row["id"]]["response"].get("error"):
            raise TranslationError("Duplicate completed translation ID")
        latest[row["id"]] = row
    return latest


def accepted_translations(batch, records, reviews):
    latest = validate_records(batch, records)
    accepted, seen = {}, set()
    for review in reviews:
        row_id = review.get("id")
        row = latest.get(row_id)
        if row is None or row_id in seen:
            raise TranslationError("Unknown or duplicate review ID")
        seen.add(row_id)
        for key in ("translation_sha256", "source_content_sha256", "batch_sha256"):
            if review.get(key) != row[key]:
                raise TranslationError("Stale review hash")
        if review.get("verdict") not in {"accept", "reject"} or not all(isinstance(review.get(k), str) and review[k].strip() for k in ("reason", "evidence", "review_method")):
            raise TranslationError("Explicit review verdict and evidence required")
        if review["verdict"] == "accept":
            if row["quality_flags"]:
                raise TranslationError("Translation with mechanical/error flags cannot be accepted")
            accepted[row_id] = row
    return accepted


def ingest_translations(staging, findings, batch_path, responses_path, reviews_path):
    """Replace English question only after explicit review; retain original gold.

    Source gold review_status stays unchanged: accepting Vietnamese wording does
    not certify the English problem/gold. Every input file is hashed in export.
    """
    if not all(Path(p).is_file() for p in (batch_path, responses_path, reviews_path)):
        raise TranslationError("Batch, responses and explicit review files must all exist")
    batch = load_batch(batch_path)
    accepted = accepted_translations(batch, read_records(responses_path), read_records(reviews_path))
    rows = deepcopy(staging.to_dict(orient="records"))
    by_id = {r["id"]: r for r in rows}
    for row_id, translation in accepted.items():
        row = by_id.get(row_id)
        if row is None or row["source"] != "math_vi" or row["language"] != "en" or row["status"] != "deferred" or row["reason_codes"] != ["deferred_translation"]:
            raise TranslationError("Accepted source is not a structurally eligible English MATH row")
        if content_hash(row) != row["content_sha256"] or any(row[k] != translation[t] for k, t in [("content_sha256", "source_content_sha256"), ("source_revision", "source_revision"), ("manifest_sha256", "manifest_sha256"), ("gold", "gold")]) or row["question"] != translation["problem_en"]:
            raise TranslationError("Translation does not match current staging source/hash")
        row["question_en"] = row["question"]
        row["before_translation_sha256"] = row["content_sha256"]
        row["question"], row["language"], row["status"], row["reason_codes"] = translation["question"], "vi", "eligible", []
        row["translation_review_status"] = "assistant_reviewed"
        row["translation_provenance"] = {k: translation[k] for k in ("translation_sha256", "batch_sha256", "prompt_sha256", "model_spec_sha256", "source_content_sha256")}
        row["content_sha256"] = content_hash(row)
    inputs = {name: {"path": str(Path(p)), "sha256": sha256(Path(p).read_bytes()).hexdigest()}
              for name, p in [("batch", batch_path), ("responses", responses_path), ("reviews", reviews_path)]}
    inputs["accepted_rows"] = len(accepted)
    return pd.DataFrame(rows, columns=list(dict.fromkeys(k for row in rows for k in row))), findings.copy(deep=True), inputs
